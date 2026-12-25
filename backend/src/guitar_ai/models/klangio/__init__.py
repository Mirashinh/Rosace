"""Klangio guitar strumming transcription: when an acoustic guitar is strummed, down or up."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import torch

from ..base import ProgressFn, RawStrums, load_mono
from .vendor.model import FRAMES_PER_SECOND, SAMPLE_RATE, RegressionWithChordsCRNN

SEGMENT = 10 * SAMPLE_RATE  # the model hears ten seconds at a time
FRAMES = SEGMENT * FRAMES_PER_SECOND // SAMPLE_RATE


class KlangioStrums:
    def load(self, weights: Path, device: str) -> None:
        state = torch.load(weights, map_location="cpu", weights_only=True)["state_dict"]
        self._model = RegressionWithChordsCRNN()
        self._model.load_state_dict({k.removeprefix("model."): v for k, v in state.items()})
        self._model.eval().to(device)
        self._device = device

    def predict(self, audio: Path, progress: ProgressFn) -> RawStrums:
        """Segments overlap by half and only their middle is used, as upstream does."""
        samples = load_mono(audio, SAMPLE_RATE)
        length = -(-len(samples) // SEGMENT) * SEGMENT
        padded = np.pad(samples, (0, length - len(samples)))
        starts = range(0, length - SEGMENT + 1, SEGMENT // 2)
        strums, chords = [], []
        with torch.inference_mode():
            for i, start in enumerate(starts):
                progress("Listening for strums", i / len(starts))
                part = torch.from_numpy(padded[start : start + SEGMENT])[None].to(self._device)
                middle = slice(
                    0 if start == 0 else FRAMES // 4,
                    FRAMES if i + 1 == len(starts) else FRAMES * 3 // 4,
                )
                for parts, output in zip((strums, chords), self._model(part), strict=True):
                    parts.append(output[0, middle].cpu().numpy())
        frames = len(samples) * FRAMES_PER_SECOND // SAMPLE_RATE + 1
        return RawStrums(
            np.concatenate(strums)[:frames].astype(np.float32),
            FRAMES_PER_SECOND,
            extras={"chords": np.concatenate(chords)[:frames].astype(np.float16)},
        )
