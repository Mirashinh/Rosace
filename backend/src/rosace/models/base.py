"""The contract every AI model adapter follows.

An adapter does exactly one job: turn audio into a *raw prediction*, expressed in
our own types. It knows nothing about the API, the database, caching or the UI.
Adding a model means writing one adapter and one entry in ``registry.py``.

Musical interpretation (building measures, smoothing chords) deliberately lives
elsewhere, in ``rosace.analysis``. That keeps raw predictions untouched and
lets us change the interpretation later without running the network again.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Protocol

import numpy as np

# "tab": strings and frets. "notes": a second opinion on the guitar, pitches only.
# "strums": down and up strokes.
AnalysisKind = Literal["beats", "chords", "stems", "tab", "notes", "strums"]
StemName = Literal["vocals", "guitar", "bass", "drums", "piano", "other"]

# Called with (stage, fraction). Fraction is None when it cannot be measured.
ProgressFn = Callable[[str, float | None], None]


@dataclass(frozen=True)
class WeightFile:
    url: str | None  # None: used if the file is there, never downloaded
    filename: str
    sha256: str
    size_bytes: int


@dataclass(frozen=True)
class ModelSpec:
    """Everything the app must know about a model *without* importing it."""

    id: str
    kind: AnalysisKind
    name: str
    description: str
    adapter: str  # "module:ClassName", imported lazily inside the worker process
    version: str  # upstream release or commit
    adapter_version: int  # bump when our own pre/post-processing changes the output
    weights: WeightFile
    code_license: str
    weights_license: str
    homepage: str
    device: Literal["cpu", "mps"]
    config: dict = field(default_factory=dict)
    listens_to: Literal["recording", "guitar"] = "recording"  # "guitar": the separated stem
    # Set when people must accept a licence and download the file themselves.
    manual_page: str | None = None


@dataclass
class RawBeats:
    """Beat and downbeat times in seconds, exactly as the model reported them."""

    beats: np.ndarray
    downbeats: np.ndarray
    beat_confidence: np.ndarray | None = None  # None when the model offers no score
    extras: dict[str, np.ndarray] = field(default_factory=dict)


@dataclass
class RawChords:
    """Per-frame class scores, before any smoothing.

    Frame ``i`` covers ``[boundaries[i], boundaries[i + 1])`` in seconds.
    """

    scores: np.ndarray  # (frames, classes), unnormalised logits
    labels: list[str]  # class index -> Harte-style label, e.g. "A:min7", "N"
    boundaries: np.ndarray  # (frames + 1,)
    extras: dict[str, np.ndarray] = field(default_factory=dict)


@dataclass
class RawStems:
    """One signal per instrument, sample for sample as long as the recording."""

    rate: int
    stems: dict[str, np.ndarray]  # StemName -> (frames, channels), float32


@dataclass
class RawTab:
    """Per-frame probabilities for six strings, low E first."""

    frets: np.ndarray  # (frames, 6, 21): silent, then frets 0 to 19
    onsets: np.ndarray  # (frames, 6)
    frames_per_second: float
    extras: dict[str, np.ndarray] = field(default_factory=dict)


@dataclass
class RawNotes:
    """Notes without strings: MIDI pitch, start and end in seconds."""

    pitch: np.ndarray
    onset: np.ndarray
    offset: np.ndarray
    extras: dict[str, np.ndarray] = field(default_factory=dict)


@dataclass
class RawStrums:
    """Per-frame scores that peak where a hand strums, one column per kind of stroke."""

    scores: np.ndarray  # (frames, 3): down, up, other (muted)
    frames_per_second: float
    extras: dict[str, np.ndarray] = field(default_factory=dict)


class BeatTracker(Protocol):
    def load(self, weights: Path, device: str) -> None: ...
    def predict(self, audio: Path, progress: ProgressFn) -> RawBeats: ...


class ChordRecognizer(Protocol):
    def load(self, weights: Path, device: str) -> None: ...
    def predict(self, audio: Path, progress: ProgressFn) -> RawChords: ...


class SourceSeparator(Protocol):
    def load(self, weights: Path, device: str) -> None: ...
    def predict(self, audio: Path, progress: ProgressFn) -> RawStems: ...


class TabTranscriber(Protocol):
    def load(self, weights: Path, device: str) -> None: ...
    def predict(self, audio: Path, progress: ProgressFn) -> RawTab: ...


class NoteTranscriber(Protocol):
    def load(self, weights: Path, device: str) -> None: ...
    def predict(self, audio: Path, progress: ProgressFn) -> RawNotes: ...


class StrumRecognizer(Protocol):
    def load(self, weights: Path, device: str) -> None: ...
    def predict(self, audio: Path, progress: ProgressFn) -> RawStrums: ...


def load_mono(path: Path, sample_rate: int) -> np.ndarray:
    """Read our canonical FLAC as mono float32 at the rate a model expects."""
    import soundfile as sf
    import soxr

    samples, rate = sf.read(path, dtype="float32", always_2d=True)
    mono = samples.mean(axis=1)
    if rate != sample_rate:
        mono = soxr.resample(mono, rate, sample_rate)
    return mono.astype(np.float32, copy=False)
