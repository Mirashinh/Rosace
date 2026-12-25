"""Recognising a recording by its sound, even as a compressed copy or with its start cut off.

After Haitsma and Kalker, "A Highly Robust Audio Fingerprinting System" (2002): 32 bits for every
tenth of a second, that say between which neighbouring bands the energy shifts, and which way.
Loudness, tone controls and compression hardly change them. Two recordings that have nothing to do
with each other agree on half of the bits, by chance.
"""

from __future__ import annotations

import numpy as np
import soxr

RATE = 11025
WINDOW, HOP = 4096, 1024
FINER = 4  # a recording is read this much more finely than what it is compared with
STEP = HOP / RATE  # seconds
EDGES = np.round(np.geomspace(150, 3000, 34) * WINDOW / RATE).astype(int)
FARTHEST = round(5 / STEP)  # how much of the start may be missing or added
ENOUGH = 0.6  # share of the clip that must be there


def fingerprint(samples: np.ndarray, rate: int, finer: int = 1) -> np.ndarray:
    mono = samples.mean(axis=1) if samples.ndim == 2 else samples
    mono = soxr.resample(mono.astype(np.float32), rate, RATE)
    mono = np.pad(mono, WINDOW // 2)
    frames = np.lib.stride_tricks.sliding_window_view(mono, WINDOW)[:: HOP // finer]
    power = np.abs(np.fft.rfft(frames * np.hanning(WINDOW).astype(np.float32), axis=1)) ** 2
    bands = np.log(np.add.reduceat(power, EDGES, axis=1)[:, :33] + 1e-9)
    slope = bands[:, :-1] - bands[:, 1:]
    return np.packbits(slope[finer:] > slope[:-finer], axis=1).view(np.uint32)[:, 0]


def compare(recording: np.ndarray, clip: np.ndarray) -> tuple[float, float]:
    """Share of equal bits where the two fit best, and how much later the recording is, in seconds.

    ``recording`` must be read FINER times as finely as ``clip``.
    """
    best = (0.0, 0.0)
    for part in range(FINER):
        ours = recording[part::FINER]
        for later in range(-FARTHEST, FARTHEST + 1):
            first, skipped = max(later, 0), max(-later, 0)
            length = min(len(ours) - first, len(clip) - skipped)
            if length < ENOUGH * len(clip):
                continue
            wrong = np.bitwise_count(
                ours[first : first + length] ^ clip[skipped : skipped + length]
            ).sum()
            best = max(best, (1 - float(wrong) / (32 * length), (later + part / FINER) * STEP))
    return best
