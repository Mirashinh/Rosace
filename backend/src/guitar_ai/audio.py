"""Decoding with ffmpeg, preparing video, and waveform peaks for drawing."""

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
    video: dict | None  # ffprobe's description of the picture, if there is one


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
            + ["-show_format", "-show_streams", str(path)],
            timeout=60,
        )
    except subprocess.CalledProcessError:
        raise AudioError(
            "This file is not a readable MP3, WAV, FLAC, M4A or MP4 recording."
        ) from None
    data = json.loads(output)
    streams = data.get("streams", [])
    stream = next((s for s in streams if s["codec_type"] == "audio"), None)
    if not stream:
        raise AudioError("This file contains no audio.")
    # Cover art is stored as a one-image video. It is not something to watch.
    video = next(
        (
            s
            for s in streams
            if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")
        ),
        None,
    )
    kind = FORMATS.get(data["format"]["format_name"].split(",")[0], "Audio")
    tags = {k.lower(): v.strip() for k, v in data["format"].get("tags", {}).items()}
    return AudioInfo(
        format="MP4" if video and kind == "M4A" else kind,
        sample_rate=int(stream["sample_rate"]),
        channels=int(stream["channels"]),
        title=tags.get("title") or None,
        artist=tags.get("artist") or None,
        video=video if kind == "M4A" else None,
    )


def decode(source: Path, target: Path, *, align: bool = False) -> float:
    """Decode once to the canonical FLAC used by both the player and the models.

    MP3 decoders disagree about start padding by tens of milliseconds. Sharing a
    single decoded file is what keeps beats aligned with what you hear.

    In a video the sound may start after the picture. ``align`` keeps that silence,
    so second 0 of the audio is second 0 of the video.
    Returns the duration in seconds.
    """
    filters = "aformat=channel_layouts=mono|stereo"
    if align:
        filters = f"aresample=async=1:first_pts=0,{filters}"
    try:
        _run(
            ["ffmpeg", "-v", "error", "-y", *_INPUT_FLAGS, "-i", str(source)]
            + ["-map", "0:a:0", "-vn", "-map_metadata", "-1"]
            + ["-af", filters]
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


def extract_video(source: Path, target: Path, video: dict) -> None:
    """The picture alone, as H.264, which every browser plays.

    The sound is dropped on purpose: what you hear always comes from the audio engine.
    """
    if video["codec_name"] == "h264" and video.get("pix_fmt") in ("yuv420p", "yuvj420p"):
        codec = ["-c:v", "copy"]  # fast, and nothing is lost
    else:
        codec = ["-vf", "scale=-2:'min(720,ih)'", "-pix_fmt", "yuv420p"]
        codec += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-g", "60"]
    try:
        _run(
            ["ffmpeg", "-v", "error", "-y", *_INPUT_FLAGS, "-i", str(source)]
            + ["-map", f"0:{video['index']}", "-an", "-map_metadata", "-1", *codec]
            + ["-t", str(MAX_DURATION + 1), "-movflags", "+faststart", str(target)],
            timeout=1800,
        )
    except subprocess.CalledProcessError:
        raise AudioError("The picture in this video is damaged and could not be read.") from None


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
