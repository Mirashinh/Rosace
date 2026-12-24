"""HTDemucs 6s (Meta): separation into vocals, drums, bass, guitar, piano and other."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf
import soxr
import torch
from demucs.apply import apply_model
from demucs.hf import load_safetensors_model

from .base import ProgressFn, RawStems


class DemucsSeparator:
    def load(self, weights: Path, device: str) -> None:
        # Safetensors holds only numbers; the class name in its metadata is trusted
        # because the whole file is checked against a pinned hash.
        self._model = load_safetensors_model(weights).eval()
        self._device = device

    def predict(self, audio: Path, progress: ProgressFn) -> RawStems:
        progress("Preparing audio", None)
        samples, rate = sf.read(audio, dtype="float32", always_2d=True)
        frames, channels = samples.shape
        model_rate = self._model.samplerate
        stereo = samples if channels == 2 else samples.repeat(2, axis=1)
        if rate != model_rate:
            stereo = soxr.resample(stereo, rate, model_rate)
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

        stems = {}
        for name, stem in zip(self._model.sources, estimates, strict=True):
            stem = stem.T if channels == 2 else stem.mean(axis=0)[:, None]
            if rate != model_rate:
                stem = soxr.resample(stem, model_rate, rate)
            # Exactly as long as the recording, so sample n is the same moment in both.
            missing = max(frames - len(stem), 0)
            stems[name] = np.pad(stem, ((0, missing), (0, 0))) if missing else stem[:frames]
        return RawStems(rate=rate, stems=stems)
