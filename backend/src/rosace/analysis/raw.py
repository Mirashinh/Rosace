"""Writing raw predictions to disk, exactly as a model gave them. Called in the worker process."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import soundfile as sf

from ..audio import compute_peaks
from ..models.base import AnalysisKind, RawBeats, RawChords, RawNotes, RawStems, RawStrums, RawTab

Raw = RawBeats | RawChords | RawStems | RawTab | RawNotes | RawStrums


def save_raw(folder: Path, raw: Raw, audio: Path) -> None:
    """Called in the worker process."""
    if isinstance(raw, RawStems):
        _save_stems(folder, raw, audio)
        return
    if isinstance(raw, RawBeats):
        arrays = {"beats": raw.beats, "downbeats": raw.downbeats}
        if raw.beat_confidence is not None:
            arrays["beat_confidence"] = raw.beat_confidence
    elif isinstance(raw, RawTab):
        arrays = {
            "frets": raw.frets,
            "onsets": raw.onsets,
            "frames_per_second": np.array(raw.frames_per_second),
        }
    elif isinstance(raw, RawNotes):
        arrays = {"pitch": raw.pitch, "onset": raw.onset, "offset": raw.offset}
    elif isinstance(raw, RawStrums):
        arrays = {"scores": raw.scores, "frames_per_second": np.array(raw.frames_per_second)}
    else:
        arrays = {
            "scores": raw.scores,
            "boundaries": raw.boundaries,
            "labels": np.array(raw.labels),
        }
    extras = {f"extra_{name}": value for name, value in raw.extras.items()}
    np.savez_compressed(folder / "raw.npz", **arrays, **extras)


def _rms(samples: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(samples), dtype=np.float64)))


def _decibels(level: float, reference: float) -> float:
    return round(20 * float(np.log10(max(level, 1e-7) / max(reference, 1e-7))), 1)


def _save_stems(folder: Path, raw: RawStems, audio: Path) -> None:
    """One FLAC per instrument, and ``rest.flac``: the recording minus the named ones.

    The model's stems do not add up exactly to the recording. The player uses "rest"
    instead of the model's own "other", so with everything switched on you hear the
    original. The model's "other" is kept too, untouched.
    """
    rest, _ = sf.read(audio, dtype="float32", always_2d=True)
    loudness = _rms(rest)
    levels = {}
    for name, stem in raw.stems.items():
        path = folder / f"{name}.flac"
        sf.write(path, stem, raw.rate, subtype="PCM_16")
        if name != "other":
            rest -= sf.read(path, dtype="float32", always_2d=True)[0]  # as stored, so rounded
            levels[name] = _decibels(_rms(stem), loudness)
    levels["other"] = _decibels(_rms(rest), loudness)
    (folder / "levels.json").write_text(json.dumps(levels))
    compute_peaks(folder / "guitar.flac").tofile(folder / "guitar.i8")
    sf.write(folder / "rest.flac", rest, raw.rate, subtype="PCM_16")


# The last file each kind of result writes; without it a result is not usable.
RESULT_FILE: dict[AnalysisKind, str] = {
    "beats": "raw.npz",
    "chords": "raw.npz",
    "stems": "rest.flac",
    "tab": "raw.npz",
    "notes": "raw.npz",
    "strums": "raw.npz",
}
