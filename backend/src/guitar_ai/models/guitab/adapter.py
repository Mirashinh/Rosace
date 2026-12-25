"""Guitab E25 (Daniele Morotti): strings and frets from the sound of one guitar."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from safetensors import safe_open
from safetensors.torch import load_file

from ..base import ProgressFn, RawTab, load_mono
from .vendor.inference import compute_cqt, predict
from .vendor.model import TabModel
from .vendor.notes import FPS, SR


class GuitabTranscriber:
    def load(self, weights: Path, device: str) -> None:
        with safe_open(weights, "pt") as file:
            size = json.loads(file.metadata()["size"])
        self._model = TabModel(size)
        self._model.load_state_dict(load_file(weights))
        self._model.eval().to(device)
        self._device = device

    def predict(self, audio: Path, progress: ProgressFn) -> RawTab:
        progress("Preparing audio", None)
        features = compute_cqt(load_mono(audio, SR))
        progress("Finding strings and frets", None)
        frets, onsets = predict(self._model, features, self._device)
        return RawTab(frets.astype(np.float16), onsets.astype(np.float16), FPS)
