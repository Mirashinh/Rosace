"""HTDemucs 6s (Meta): separation into vocals, drums, bass, guitar, piano and other."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import torch
from demucs.apply import apply_model
from demucs.hf import load_safetensors_model

from .base import ProgressFn, RawStems
from .stems import separate


class DemucsSeparator:
    def load(self, weights: Path, device: str) -> None:
        # Safetensors holds only numbers; the class name in its metadata is trusted
        # because the whole file is checked against a pinned hash.
        self._model = load_safetensors_model(weights).eval()
        self._device = device

    def predict(self, audio: Path, progress: ProgressFn) -> RawStems:
        def network(stereo: np.ndarray) -> dict[str, np.ndarray]:
            mix = torch.from_numpy(stereo.T.copy())
            # The normalisation upstream uses.
            loudness = mix.mean(0)
            mean, spread = loudness.mean(), loudness.std() + 1e-8

            def on_chunk(state: dict) -> None:
                if state["state"] == "start":
                    progress("Separating instruments", state["segment_offset"] / mix.shape[1])

            with torch.inference_mode():
                # shifts=0: the same recording always gives the same stems.
                estimates = apply_model(
                    self._model,
                    ((mix - mean) / spread)[None],
                    shifts=0,
                    overlap=0.25,
                    device=self._device,
                    callback=on_chunk,
                )[0]
                # In place: six stereo stems of a long recording take gigabytes.
                estimates = estimates.mul_(spread).add_(mean).numpy()
            progress("Separating instruments", 1.0)
            return {n: s.T for n, s in zip(self._model.sources, estimates, strict=True)}

        return separate(audio, self._model.samplerate, network, progress)
