"""What every separator needs around its network: rate, channels and exact length."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import numpy as np
import soundfile as sf
import soxr

from .base import ProgressFn, RawStems

# Takes stereo (frames, 2) at the model's rate; returns stem name -> same shape.
Network = Callable[[np.ndarray], dict[str, np.ndarray]]


def separate(audio: Path, model_rate: int, network: Network, progress: ProgressFn) -> RawStems:
    progress("Preparing audio", None)
    samples, rate = sf.read(audio, dtype="float32", always_2d=True)
    frames, channels = samples.shape
    stereo = samples if channels == 2 else samples.repeat(2, axis=1)
    if rate != model_rate:
        stereo = soxr.resample(stereo, rate, model_rate)

    stems = {}
    for name, stem in network(stereo).items():
        stem = stem if channels == 2 else stem.mean(axis=1)[:, None]
        if rate != model_rate:
            stem = soxr.resample(stem, model_rate, rate)
        # Exactly as long as the recording, so sample n is the same moment in both.
        missing = max(frames - len(stem), 0)
        stems[name] = np.pad(stem, ((0, missing), (0, 0))) if missing else stem[:frames]
    return RawStems(rate=rate, stems=stems)
