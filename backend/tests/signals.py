"""Nonmusical test signals with exactly known timing."""

from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

RATE = 44100


def tone(freqs: list[float], seconds: float, rate: int = RATE) -> np.ndarray:
    t = np.arange(round(seconds * rate)) / rate
    return sum(np.sin(2 * np.pi * f * t) for f in freqs) * 0.6 / len(freqs)


def clicks(times: np.ndarray, accents: np.ndarray, seconds: float, rate: int = RATE) -> np.ndarray:
    """Decaying blips at the given times; accented ones are lower and louder."""
    out = np.zeros(round(seconds * rate))
    n = round(0.06 * rate)
    t = np.arange(n) / rate
    for time, accent in zip(times, accents, strict=True):
        f, gain = (700, 0.9) if accent else (1500, 0.45)
        i = round(time * rate)
        blip = gain * np.sin(2 * np.pi * f * t) * np.exp(-t * 60)
        end = min(i + n, len(out))
        out[i:end] += blip[: end - i]
    return out


def stereo_noise(seconds: float, rate: int = RATE) -> np.ndarray:
    """Independent noise per channel, with the left clearly louder."""
    rng = np.random.default_rng(0)
    return rng.normal(size=(round(seconds * rate), 2)) * [0.2, 0.05]


def write(path: Path, samples: np.ndarray, rate: int = RATE) -> Path:
    """Write WAV directly, or any other format through ffmpeg."""
    if path.suffix == ".wav":
        sf.write(path, samples, rate, subtype="PCM_16")
        return path
    wav = write(path.with_suffix(".tmp.wav"), samples, rate)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", wav, path], check=True)
    wav.unlink()
    return path
