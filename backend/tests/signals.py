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


def plucks(notes: list[tuple[int, float]], seconds: float, rate: int = RATE) -> np.ndarray:
    """Plucked strings (Karplus-Strong) at (MIDI pitch, time)."""
    from scipy.signal import lfilter

    out, rng = np.zeros(round(seconds * rate)), np.random.default_rng(0)
    for pitch, time in notes:
        period = round(rate / (440 * 2 ** ((pitch - 69) / 12)) - 0.5)
        start = round(time * rate)
        burst = np.zeros(min(round(0.8 * rate), len(out) - start))
        burst[:period] = rng.uniform(-1, 1, period)
        loop = np.zeros(period + 2)
        loop[0], loop[period], loop[period + 1] = 1, -0.498, -0.498
        out[start : start + len(burst)] += 0.5 * lfilter([0.5, 0.5], loop, burst)
    return out


def write(path: Path, samples: np.ndarray, rate: int = RATE) -> Path:
    """Write WAV directly, or any other format through ffmpeg."""
    if path.suffix == ".wav":
        sf.write(path, samples, rate, subtype="PCM_16")
        return path
    wav = write(path.with_suffix(".tmp.wav"), samples, rate)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", wav, path], check=True)
    wav.unlink()
    return path


def video(
    path: Path,
    flashes: list[float],
    seconds: float,
    *,
    sound_starts: float = 0,
    codec: str = "libx264",
    size: str = "320x180",
) -> Path:
    """Black video that is white for 0.1 s at each flash, with a click at the same moments.

    ``sound_starts`` begins the audio track that much later than the picture, as
    some recordings do. Flashes before it are silent.
    """
    times = np.array([t - sound_starts for t in flashes if t >= sound_starts])
    wav = path.with_suffix(".tmp.wav")
    write(wav, clicks(times, np.ones(len(times)), seconds - sound_starts))
    lit = "+".join(f"between(t,{t - 0.001},{t + 0.099})" for t in flashes)
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y"]
        + ["-f", "lavfi", "-i", f"color=black:s={size}:r=30:d={seconds}"]
        + ["-itsoffset", str(sound_starts), "-i", wav]
        + ["-vf", f"drawbox=color=white:t=fill:enable='{lit}'", "-map", "0:v", "-map", "1:a"]
        + ["-c:v", codec, "-pix_fmt", "yuv420p", "-c:a", "aac", path],
        check=True,
    )
    wav.unlink()
    return path


def bright_frames(path: Path) -> list[float]:
    """Times at which a video turns white, as a player shows them."""
    command = ["ffprobe", "-v", "error", "-f", "lavfi", "-i", f"movie={path},signalstats"]
    command += ["-show_entries", "frame=pts_time:frame_tags=lavfi.signalstats.YAVG"]
    rows = subprocess.run([*command, "-of", "csv=p=0"], check=True, capture_output=True, text=True)
    frames = [[float(v) for v in row.split(",")[:2]] for row in rows.stdout.split()]
    pairs = zip([(0, 0), *frames], frames, strict=False)
    return [time for (_, before), (time, light) in pairs if light > 128 >= before]
