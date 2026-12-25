"""The app's shared musical and API types.

Rules that every type follows:
* times are seconds in the canonical audio file, never MIDI ticks or frames;
* confidence is ``None`` when a model does not provide one;
* provenance (``ModelRun``) says exactly which model produced a result.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from .models.base import AnalysisKind, StemName

# How the guitar is tuned. "auto": standard, or Drop D if its low notes say so.
TuningName = Literal["standard", "drop_d", "half_down", "whole_down", "dadgad", "open_g", "open_d"]
TuningChoice = Literal["auto"] | TuningName
HIGHEST_CAPO = 9
JobStatus = Literal["queued", "running", "done", "failed", "cancelled"]
# "combined": the best tab of everything known. "guitab": exactly what Guitab hears.
# "reviewed": the combined tab with the changes of an AI review, or without them if there is none.
TabReading = Literal["combined", "guitab", "reviewed"]
# What a review did to a note. "moved": the same pitch elsewhere on the neck.
ReviewMark = Literal["moved", "changed", "added"]
ChordLevel = Literal["simple", "beginner"]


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
    run: ModelRun


class StemAnalysis(BaseModel):
    """The instruments, in mixer order. Together they add up to the recording."""

    stems: list[StemName] = ["guitar", "vocals", "bass", "drums", "piano", "other"]
    levels: dict[StemName, float]  # average loudness against the whole recording, in dB
    run: ModelRun


class Correction(BaseModel):
    """What the owner says about one note. In seconds and pitches, so that it outlives a draft."""

    time: float = Field(ge=0, allow_inf_nan=False)  # when the note is heard, or a new one starts
    pitch: int | None = Field(default=None, ge=0, le=127)  # what was wrong; None for a new note
    to_time: float | None = Field(default=None, ge=0, allow_inf_nan=False)  # None: same place
    to_pitch: int | None = Field(default=None, ge=0, le=127)  # None: there is no note
    to_string: int | None = Field(default=None, ge=1, le=6)

    @model_validator(mode="after")
    def _says_something(self) -> Correction:
        if self.pitch is None and self.to_pitch is None:
            raise ValueError("A correction needs a note")
        if (self.to_pitch is None) != (self.to_string is None):
            raise ValueError("A corrected note needs both a pitch and a string")
        return self


class CorrectionsUpdate(BaseModel):
    corrections: list[Correction] = Field(max_length=20_000)


class TabNote(BaseModel):
    string: int  # 1 is the high E
    fret: int  # counted from the capo
    tied: bool  # still sounding, not struck again
    sure: bool | None  # heard by both models; None when only one model listened
    review: ReviewMark | None = None
    time: float  # when it was heard, which is not exactly where it is written
    correction: int | None = None  # its number in the list of corrections


class TabBeat(BaseModel):
    """One column of the tab. No notes means a rest."""

    start: float
    value: int  # 1 whole, 2 half, 4 quarter, up to 32
    dots: int
    triplet: bool
    notes: list[TabNote]
    strum: Literal["down", "up"] | None = None  # crossed string by string, slowly enough to tell


class TabBar(BaseModel):
    number: int
    start: float
    end: float
    beats: int
    edges: list[float]  # when every beat starts, and the end of the bar
    content: list[TabBeat]


class WrittenTab(BaseModel):
    bars: list[TabBar]
    notes: int
    left_out: int  # impossible to play in this tuning, or outside every bar
    tuning: list[int]  # MIDI pitch of the open strings without capo, high E first
    tuning_name: TuningName  # also says what "auto" found
    capo: int  # frets are counted from here


class OriginalTab(BaseModel):
    """What was really played, from a data set that has this very recording. No model made it."""

    source: str
    clip: str  # its name there
    likeness: float  # share of equal bits in the fingerprints; 0.5 is chance
    tab: WrittenTab
    chords: list[ChordEvent]


class TabAnalysis(WrittenTab):
    """What the models heard."""

    reading: TabReading
    sure: int
    run: ModelRun
    second: ModelRun | None  # the second opinion, if it was used
    has_second: bool  # whether there is one to use
    separator: str  # what isolated the guitar
    has_review: bool = False  # whether a review changed anything in this very draft
    corrected: bool = False  # whether the corrections are in it
    corrections: list[Correction] = Field(default_factory=list)  # all of them, either way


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


class ChatGPTAccount(BaseModel):
    id: str  # the registration OpenAI issued; no secret
    email: str | None


class ChatGPTStatus(BaseModel):
    """Whether a review can be asked for. Tokens never leave the backend."""

    available: bool  # False when the app was started offline
    signed_in: bool = False
    plan_allowed: bool = False  # signed in, and allowed to use the plan
    email: str | None = None
    accounts: list[ChatGPTAccount] = Field(default_factory=list)  # used on this Mac before
    signing_in: bool = False
    message: str | None = None


class SignInRequest(BaseModel):
    account: str | None = Field(default=None, max_length=300)  # None: another account


class ReviewModel(BaseModel):
    id: str
    name: str


class RemovedNote(BaseModel):
    bar: int
    time: float
    string: int
    fret: int


class ReviewPassage(BaseModel):
    number: int
    start: float
    end: float
    first_bar: int
    last_bar: int
    notes: int  # in the draft
    status: Literal["waiting", "done", "failed"] = "waiting"
    error: str | None = None
    moved: int = 0
    changed: int = 0
    added: int = 0
    removed: list[RemovedNote] = Field(default_factory=list)
    refused: int = 0  # proposals that are impossible, or that the second look did not confirm


class ReviewState(BaseModel):
    """The review of one draft. Another tuning, or other beats, make another draft."""

    song_id: str
    steady: bool
    status: Literal["none", "running", "paused", "done"]
    stage: str | None = None
    error: str | None = None  # why it stopped
    model_name: str | None = None
    passages: list[ReviewPassage]
    requests_per_passage: int  # at most
    frames_per_passage: int  # video frames sent with every request, 0 without a video


class ReviewRequest(BaseModel):
    model: str = Field(min_length=1, max_length=200)
    model_name: str = Field(min_length=1, max_length=80)
    steady: bool = True
    passages: list[int] | None = None  # None: everything unfinished. Numbers: exactly these
    video: bool = True
    fresh: bool = False  # start over instead of going on
    agreed: Literal[True]  # the owner was told what is sent, and said yes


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


class PhoneSong(BaseModel):
    """What a paired iPhone gets to know about a song. No file names and no web addresses."""

    id: str
    title: str
    artist: str | None
    duration: float
    created_at: float
    last_opened_at: float | None
    analyzed: list[AnalysisKind]
    tuning: TuningChoice
    capo: int


class PairRequest(BaseModel):
    code: str = Field(max_length=20)
    name: str = Field(default="iPhone", max_length=60)


class PairResult(BaseModel):
    token: str  # shown once, to the phone that asked
    mac: str  # what this Mac is called


class Phone(BaseModel):
    id: str
    name: str
    paired_at: float
    last_seen_at: float | None


class PhoneSwitch(BaseModel):
    on: bool


class PhoneStatus(BaseModel):
    """For Settings on the Mac. Never sent to a phone."""

    on: bool
    address: str | None  # of this Mac in the home network, while it is on
    port: int
    code: str | None  # None once it was used, expired, or was guessed at too often
    code_seconds: float | None
    link: str | None  # address and code, for the QR code
    phones: list[Phone]
    message: str | None  # why it was turned off
