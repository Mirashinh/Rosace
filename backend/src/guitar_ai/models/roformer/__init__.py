"""BS-RoFormer SW: slower separation with a cleaner guitar than Demucs."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import torch

from ..base import ProgressFn, RawStems
from ..stems import separate
from .vendor.bs_roformer import BSRoformer

STEMS = ("bass", "drums", "other", "vocals", "guitar", "piano")  # the order it was trained with
SAMPLE_RATE = 44100
CHUNK = 588_800  # samples, as in the checkpoint's own configuration
HOP = CHUNK // 2  # every moment is computed twice and blended


class RoformerSeparator:
    def load(self, weights: Path, device: str) -> None:
        state = torch.load(weights, map_location="cpu", weights_only=True)
        self._model = BSRoformer(num_stems=len(STEMS))
        self._model.load_state_dict(state.get("state_dict", state))
        self._model.eval().to(device)
        self._device = device

    def _run(self, chunk: torch.Tensor) -> torch.Tensor:
        # Half precision takes half the time; the result differs by about -60 dB.
        with torch.autocast(self._device, dtype=torch.float16, enabled=self._device != "cpu"):
            return self._model(chunk[None].to(self._device))[0].float().cpu()

    def predict(self, audio: Path, progress: ProgressFn) -> RawStems:
        def network(stereo: np.ndarray) -> dict[str, np.ndarray]:
            frames, margin = len(stereo), CHUNK - HOP
            mix = torch.nn.functional.pad(
                torch.from_numpy(stereo.T.copy()), (margin, margin + CHUNK)
            )
            window = torch.hann_window(CHUNK + 2)[1:-1] + 1e-4
            total = torch.zeros(len(STEMS), 2, mix.shape[1])
            weight = torch.zeros(mix.shape[1])
            starts = range(0, frames + margin, HOP)
            with torch.inference_mode():
                for i, start in enumerate(starts):
                    progress("Separating instruments", i / len(starts))
                    part = slice(start, start + CHUNK)
                    total[..., part] += self._run(mix[:, part]) * window
                    weight[part] += window
                total /= weight.clamp_min(1e-8)
            progress("Separating instruments", 1.0)
            stems = total[..., margin : margin + frames].numpy()
            return {name: stem.T for name, stem in zip(STEMS, stems, strict=True)}

        return separate(audio, SAMPLE_RATE, network, progress)
