"""Decoding with ffmpeg, and waveform peaks for drawing."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import soundfile as sf

MAX_DURATION = 30 * 60  # seconds; the player holds decoded audio in memory
PEAKS_PER_SECOND = 200


class AudioError(Exception):
    """A problem with the recording, worded for the person importing it."""


@dataclass(frozen=True)
class AudioInfo:
    format: str
    sample_rate: int
    channels: int
    title: str | None
    artist: str | None


# Demuxers we accept. Naming them also stops ffmpeg from treating a playlist
# file as audio and following the paths or URLs inside it.
FORMATS = {
    "mp3": "MP3",
    "wav": "WAV",
    "flac": "FLAC",
    "mov": "M4A",  # ffmpeg reports MP4/M4A as "mov,mp4,m4a,..."
}
_INPUT_FLAGS = ["-protocol_whitelist", "file", "-format_whitelist", "mp3,wav,flac,mov"]


def _run(command: list[str], timeout: float) -> bytes:
    try:
        return subprocess.run(command, check=True, capture_output=True, timeout=timeout).stdout
    except subprocess.TimeoutExpired:
        raise AudioError("FFmpeg took too long to read this recording. Try again.") from None
    except FileNotFoundError:
        raise AudioError("FFmpeg is not installed. Install it with: brew install ffmpeg") from None


def probe(path: Path) -> AudioInfo:
    try:
        output = _run(
            ["ffprobe", "-v", "error", *_INPUT_FLAGS, "-print_format", "json"]
            + ["-show_format", "-show_streams", "-select_streams", "a:0", str(path)],
            timeout=60,
        )
    except subprocess.CalledProcessError:
        raise AudioError("This file is not a readable MP3, WAV, FLAC or M4A recording.") from None
    data = json.loads(output)
    if not data.get("streams"):
        raise AudioError("This file contains no audio.")
    stream = data["streams"][0]
    tags = {k.lower(): v.strip() for k, v in data["format"].get("tags", {}).items()}
    return AudioInfo(
        format=FORMATS.get(data["format"]["format_name"].split(",")[0], "Audio"),
        sample_rate=int(stream["sample_rate"]),
        channels=int(stream["channels"]),
        title=tags.get("title") or None,
        artist=tags.get("artist") or None,
    )


def decode(source: Path, target: Path) -> float:
    """Decode once to the canonical FLAC used by both the player and the models.

    MP3 decoders disagree about start padding by tens of milliseconds. Sharing a
    single decoded file is what keeps beats aligned with what you hear.
    Returns the duration in seconds.
    """
    try:
        _run(
            ["ffmpeg", "-v", "error", "-y", *_INPUT_FLAGS, "-i", str(source)]
            + ["-map", "0:a:0", "-vn", "-map_metadata", "-1"]
            + ["-af", "aformat=channel_layouts=mono|stereo"]
            + ["-c:a", "flac", "-sample_fmt", "s32", "-bits_per_raw_sample", "24"]
            + ["-t", str(MAX_DURATION + 1), str(target)],
            timeout=600,
        )
    except subprocess.CalledProcessError:
        raise AudioError("This recording is damaged and could not be decoded.") from None
    info = sf.info(target)
    if info.frames == 0:
        raise AudioError("This recording is empty.")
    if info.duration > MAX_DURATION:
        raise AudioError(f"Recordings longer than {MAX_DURATION // 60} minutes are not supported.")
    return info.duration


def compute_peaks(path: Path) -> np.ndarray:
    """Interleaved (min, max) int8 pairs, mixed to mono, at a fixed rate."""
    with sf.SoundFile(path) as audio:
        rate, total = audio.samplerate, audio.frames
        count = max(1, int(np.ceil(total / rate * PEAKS_PER_SECOND)))
        edges = np.round(np.arange(count + 1) * rate / PEAKS_PER_SECOND).astype(int)
        samples = audio.read(dtype="float32", always_2d=True).mean(axis=1)
    starts = np.minimum(edges[:-1], total - 1)
    low, high = np.minimum.reduceat(samples, starts), np.maximum.reduceat(samples, starts)
    loudest = max(float(np.abs(samples).max()), 1e-6)
    pairs = np.stack([low, high], axis=1) / loudest
    return np.round(pairs * 127).astype(np.int8)
