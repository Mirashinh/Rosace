"""The app's shared musical and API types.

Rules that every type follows:
* times are seconds in the canonical audio file, never MIDI ticks or frames;
* confidence is ``None`` when a model does not provide one;
* provenance (``ModelRun``) says exactly which model produced a result.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from .models.base import AnalysisKind, StemName

# How the guitar is tuned. "auto": standard, or Drop D if its low notes say so.
TuningName = Literal["standard", "drop_d", "half_down", "whole_down", "dadgad", "open_g", "open_d"]
TuningChoice = Literal["auto"] | TuningName
HIGHEST_CAPO = 9
JobStatus = Literal["queued", "running", "done", "failed", "cancelled"]
# "combined": the best tab of everything known. "guitab": exactly what Guitab hears.
TabReading = Literal["combined", "guitab"]
ChordLevel = Literal["standard", "simple", "beginner"]


class Song(BaseModel):
    id: str
    title: str
    artist: str | None = None
    original_filename: str
    format: str
    sample_rate: int
    channels: int
    duration: float
    created_at: float
    last_opened_at: float | None = None
    has_video: bool = False
    source_url: str | None = None  # where it was imported from, if not a file
    analyzed: list[AnalysisKind] = Field(default_factory=list)
    tuning: TuningChoice = "auto"
    capo: int = 0  # fret of the capo, 0 without one


class SongUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    artist: str | None = Field(default=None, max_length=300)
    tuning: TuningChoice | None = None
    capo: int | None = Field(default=None, ge=0, le=HIGHEST_CAPO)


class ImportResult(BaseModel):
    song: Song
    already_in_library: bool


class YouTubeImport(BaseModel):
    url: str = Field(min_length=1, max_length=2000)


class ModelRun(BaseModel):
    """Provenance and measured cost of one inference."""

    id: str
    model_id: str
    model_name: str
    model_version: str
    adapter_version: int
    checkpoint_sha256: str
    device: str
    audio_seconds: float
    load_seconds: float
    process_seconds: float
    peak_memory_mb: float
    created_at: float


class BeatEvent(BaseModel):
    time: float
    position: int | None  # 1 = downbeat; None before any downbeat is known
    confidence: float | None


class Measure(BaseModel):
    number: int  # 0 is a pickup before the first detected downbeat
    start: float
    end: float
    beats: int


class TempoPoint(BaseModel):
    time: float
    bpm: float


class TempoMap(BaseModel):
    bpm: float | None  # typical over the song
    points: list[TempoPoint]
    varies: bool


class TempoSection(BaseModel):
    """A passage with one tempo, or with one that changes gradually."""

    start: float
    end: float
    start_bpm: float
    end_bpm: float


class BeatAnalysis(BaseModel):
    beats: list[BeatEvent]
    measures: list[Measure]
    tempo: TempoMap
    beats_per_measure: int | None  # most common count, never assumed
    meter_agreement: float | None  # share of full measures with that count
    pulse: list[BeatEvent]  # the steady beats evened out, for the metronome
    sections: list[TempoSection]
    steady: bool  # corrected reading, or exactly what the model detected
    run: ModelRun


class ChordEvent(BaseModel):
    start: float
    end: float
    label: str  # model vocabulary, e.g. "A:min7", or "N" for no chord
    root: str | None
    quality: str | None
    confidence: float | None  # mean softmax probability; not calibrated


class ChordAnalysis(BaseModel):
    chords: list[ChordEvent]
    level: ChordLevel
    raw_count: int  # chords in the untouched prediction
    run: ModelRun


class StemAnalysis(BaseModel):
    """The instruments, in mixer order. Together they add up to the recording."""

    stems: list[StemName] = ["guitar", "vocals", "bass", "drums", "piano", "other"]
    levels: dict[StemName, float]  # average loudness against the whole recording, in dB
    run: ModelRun


class TabNote(BaseModel):
    string: int  # 1 is the high E
    fret: int  # counted from the capo
    tied: bool  # still sounding, not struck again
    sure: bool | None  # heard by both models; None when only one model listened


class TabBeat(BaseModel):
    """One column of the tab. No notes means a rest."""

    start: float
    value: int  # 1 whole, 2 half, 4 quarter, up to 32
    dots: int
    triplet: bool
    notes: list[TabNote]


class TabBar(BaseModel):
    number: int
    start: float
    end: float
    beats: int
    content: list[TabBeat]


class TabAnalysis(BaseModel):
    reading: TabReading
    bars: list[TabBar]
    notes: int
    sure: int
    left_out: int  # impossible to play in this tuning, or outside every bar
    tuning: list[int]  # MIDI pitch of the open strings without capo, high E first
    tuning_name: TuningName  # also says what "auto" found
    capo: int  # frets are counted from here
    run: ModelRun
    second: ModelRun | None  # the second opinion, if it was used
    has_second: bool  # whether there is one to use
    separator: str  # what isolated the guitar


class StrumPassage(BaseModel):
    """Bars that follow each other and are strummed."""

    start: float
    end: float
    first_bar: int
    last_bar: int


class Stroke(BaseModel):
    time: float
    direction: Literal["down", "up"] | None  # None when the model scores both about the same
    score: float  # the model's own, for its best guess; not calibrated


class StrumAnalysis(BaseModel):
    """Only the strummed passages. Picked notes are not strokes, whatever the model says."""

    strokes: list[Stroke]
    passages: list[StrumPassage]
    strummed_bars: int
    bars: int  # in which the guitar plays
    clean: bool  # whether the guitar was isolated well enough to rely on this
    run: ModelRun


class Job(BaseModel):
    id: str
    song_id: str
    kind: AnalysisKind
    model_id: str
    status: JobStatus
    stage: str | None = None
    progress: float | None = None
    error: str | None = None
    from_cache: bool = False
    created_at: float
    finished_at: float | None = None


class AnalyzeRequest(BaseModel):
    kinds: list[AnalysisKind] = Field(default_factory=lambda: ["beats", "chords"], min_length=1)
    models: dict[AnalysisKind, str] = Field(default_factory=dict)
    force: bool = False  # run again even if a cached result exists


class ModelInfo(BaseModel):
    id: str
    kind: AnalysisKind
    name: str
    description: str
    version: str
    weights_license: str
    size_bytes: int
    installed: bool
    manual_page: str | None  # where to accept a licence and download it by hand


class Health(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    ffmpeg: bool
    models: list[ModelInfo]
