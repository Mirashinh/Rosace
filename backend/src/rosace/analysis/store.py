"""Content-addressed storage of raw predictions.

The cache key covers everything that can change a result. If any part differs the
key differs, so stale results are impossible and nothing is ever invalidated by
hand. Each run gets its own folder, so re-running keeps the earlier prediction.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import soundfile as sf

from ..audio import compute_peaks
from ..config import Settings
from ..db import Database
from ..models.base import (
    AnalysisKind,
    ModelSpec,
    RawBeats,
    RawChords,
    RawNotes,
    RawStems,
    RawStrums,
    RawTab,
)
from ..review.archive import Archive
from ..review.edits import apply, draft_key
from ..schemas import (
    BeatAnalysis,
    ChordAnalysis,
    ChordLevel,
    Measure,
    ModelRun,
    Song,
    StemAnalysis,
    Stroke,
    StrumAnalysis,
    TabAnalysis,
    TabReading,
    TempoSection,
)
from .chords import build_chords, count_raw
from .corrections import Corrections, correct
from .measures import build_beats, build_measures, build_tempo, estimate_meter
from .originals import Originals
from .steady import SteadyBeats, steady_beats
from .strums import find_strokes, read_strums
from .tab import Arrangement, arrange, combine, find_neck, write_tab
from .tempo_map import even_pulse

DECODER_VERSION = 1  # bump if audio.decode() ever changes its output


def cache_key(spec: ModelSpec, source_hash: str, upstream: tuple[str, ...] = ()) -> str:
    identity = {
        "audio": source_hash,
        "decoder": DECODER_VERSION,
        "model": spec.id,
        "version": spec.version,
        "adapter": spec.adapter_version,
        "checkpoint": spec.weights.sha256,
        "device": spec.device,
        "config": spec.config,
        "upstream": sorted(upstream),  # e.g. the stem a transcription was made from
    }
    return hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()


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


# Separators whose guitar has so little of other instruments that one model may add notes alone.
CLEAN_GUITAR = {"bs-roformer-sw"}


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


def _steady(raw: dict[str, np.ndarray]) -> SteadyBeats:
    return steady_beats(
        raw["beats"],
        raw["downbeats"],
        raw.get("beat_confidence"),
        raw.get("extra_downbeat_logits"),
    )


@dataclass(frozen=True)
class _Heard:
    tab: RawTab
    run: ModelRun
    notes: RawNotes | None
    second: ModelRun | None  # who heard the notes
    separator: str
    clean: bool


class AnalysisStore:
    def __init__(self, settings: Settings, db: Database):
        self.settings = settings
        self.db = db
        self.reviews = Archive(db)
        self.corrections = Corrections(db)
        self.originals = Originals(db)

    def folder(self, run_id: str) -> Path:
        return self.settings.analysis_dir / run_id

    def find(self, key: str) -> str | None:
        """The latest usable run for this key."""
        with self.db.connect() as db:
            rows = db.execute(
                "SELECT id, kind FROM runs WHERE cache_key = ? ORDER BY created_at DESC", (key,)
            ).fetchall()
        usable = (r["id"] for r in rows if (self.folder(r["id"]) / RESULT_FILE[r["kind"]]).exists())
        return next(usable, None)

    def record(self, run: ModelRun, key: str, source_hash: str, kind: AnalysisKind) -> None:
        with self.db.connect() as db:
            db.execute(
                "INSERT INTO runs (id, cache_key, source_hash, kind, info, created_at)"
                " VALUES (?,?,?,?,?,?)",
                (run.id, key, source_hash, kind, run.model_dump_json(), run.created_at),
            )

    def activate(self, song_id: str, kind: AnalysisKind, run_id: str) -> None:
        with self.db.connect() as db:
            db.execute(
                "INSERT INTO active_runs (song_id, kind, run_id) VALUES (?,?,?)"
                " ON CONFLICT (song_id, kind) DO UPDATE SET run_id = excluded.run_id",
                (song_id, kind, run_id),
            )

    def deactivate(self, song_id: str, kind: AnalysisKind) -> None:
        with self.db.connect() as db:
            db.execute("DELETE FROM active_runs WHERE song_id = ? AND kind = ?", (song_id, kind))

    def active_key(self, song_id: str, kind: AnalysisKind) -> str | None:
        """Identifies the result a song shows, for results that are made from it."""
        with self.db.connect() as db:
            row = db.execute(
                "SELECT cache_key FROM active_runs JOIN runs ON runs.id = run_id"
                " WHERE song_id = ? AND active_runs.kind = ?",
                (song_id, kind),
            ).fetchone()
        return row["cache_key"] if row else None

    def _active_row(self, song_id: str, kind: AnalysisKind):
        with self.db.connect() as db:
            return db.execute(
                "SELECT runs.id, info FROM active_runs JOIN runs ON runs.id = run_id"
                " WHERE song_id = ? AND active_runs.kind = ?",
                (song_id, kind),
            ).fetchone()

    def active_model(self, song_id: str, kind: AnalysisKind) -> str | None:
        row = self._active_row(song_id, kind)
        return ModelRun.model_validate_json(row["info"]).model_id if row else None

    def _active(self, song_id: str, kind: AnalysisKind):
        """Metadata and raw arrays of the run a song shows, or None."""
        row = self._active_row(song_id, kind)
        path = self.folder(row["id"]) / "raw.npz" if row else None
        if path is None or not path.exists():
            return None
        with np.load(path, allow_pickle=False) as arrays:
            return ModelRun.model_validate_json(row["info"]), dict(arrays)

    def stems(self, song_id: str) -> StemAnalysis | None:
        row = self._active_row(song_id, "stems")
        if not row or not (self.folder(row["id"]) / RESULT_FILE["stems"]).exists():
            return None
        levels = json.loads((self.folder(row["id"]) / "levels.json").read_text())
        return StemAnalysis(levels=levels, run=ModelRun.model_validate_json(row["info"]))

    def stem_file(self, song_id: str, filename: str) -> Path:
        """``filename`` must come from the code, never from a request."""
        if not (row := self._active_row(song_id, "stems")):
            raise LookupError("The instruments of this song are not separated yet")
        return self.folder(row["id"]) / filename

    def beats(self, song_id: str, duration: float, steady: bool = True) -> BeatAnalysis | None:
        if not (found := self._active(song_id, "beats")):
            return None
        run, raw = found
        reading = _steady(raw)
        pulse, sections = even_pulse(reading.beats, reading.downbeats)
        view = (
            reading
            if steady
            else SteadyBeats(raw["beats"], raw["downbeats"], raw.get("beat_confidence"))
        )
        beats = build_beats(view.beats, view.downbeats, view.confidence)
        measures = build_measures(beats, duration)
        meter, agreement = estimate_meter(measures)
        return BeatAnalysis(
            beats=beats,
            measures=measures,
            tempo=build_tempo(view.beats),
            pulse=build_beats(pulse, reading.downbeats, None),
            sections=[TempoSection(**vars(section)) for section in sections],
            steady=steady,
            beats_per_measure=meter,
            meter_agreement=agreement,
            run=run,
        )

    def _heard(self, song_id: str) -> _Heard | None:
        """Everything the models heard of the guitar, or None if Guitab or the stems are missing."""
        found, stems = self._active(song_id, "tab"), self._active_row(song_id, "stems")
        if not (found and stems):
            return None
        run, raw = found
        checked = self._active(song_id, "notes")
        separator = ModelRun.model_validate_json(stems["info"])
        return _Heard(
            tab=RawTab(raw["frets"], raw["onsets"], float(raw["frames_per_second"])),
            run=run,
            notes=checked
            and RawNotes(*(checked[1][name] for name in ("pitch", "onset", "offset"))),
            second=checked and checked[0],
            separator=separator.model_name,
            clean=separator.model_id in CLEAN_GUITAR,
        )

    def _grid(self, song: Song, steady: bool) -> tuple[list[Measure], np.ndarray] | None:
        """Bars and beats to write music on."""
        if not (tracked := self._active(song.id, "beats")):
            return None
        raw = tracked[1]
        view = _steady(raw) if steady else SteadyBeats(raw["beats"], raw["downbeats"], None)
        beats = build_beats(view.beats, view.downbeats, None)
        return build_measures(beats, song.duration), np.asarray(view.beats)

    def draft(
        self, song: Song, steady: bool = True, second: bool = True
    ) -> tuple[Arrangement, list[Measure], np.ndarray] | None:
        """What the models heard, arranged for the neck, with the bars and beats it is written on.

        ``second``: with the second opinion, if there is one.
        """
        return self._arrange(song, self._heard(song.id), steady, second)

    def _arrange(self, song: Song, heard: _Heard | None, steady: bool, second: bool):
        grid = self._grid(song, steady)
        if not (heard and grid):
            return None
        notes = heard.notes if second else None
        return arrange(heard.tab, notes, *grid, heard.clean, song.tuning, song.capo), *grid

    def tab(
        self,
        song: Song,
        steady: bool = True,
        reading: TabReading = "combined",
        corrected: bool = True,
    ) -> TabAnalysis | None:
        """``corrected``: with what the owner corrected. It counts in every reading."""
        heard, both = self._heard(song.id), reading != "guitab"
        if not (made := self._arrange(song, heard, steady, both)):
            return None
        draft, *grid = made
        edits = self.reviews.edits(song.id, draft_key(draft, grid[0])) if both else []
        if reading == "reviewed" and edits:
            draft = replace(draft, groups=apply(draft.groups, edits, draft.neck))
        elif reading == "reviewed":
            reading = "combined"
        corrections = self.corrections.of(song.id)
        if corrected and corrections:
            groups, lost = correct(draft.groups, corrections, draft.neck, *grid)
            draft = replace(draft, groups=groups, left_out=draft.left_out + lost)
        tab = write_tab(draft, *grid)
        return TabAnalysis(
            reading=reading,
            bars=tab.bars,
            notes=tab.notes,
            sure=tab.sure,
            left_out=tab.left_out,
            tuning=[tab.neck.tuned(string) for string in range(1, 7)],
            tuning_name=tab.neck.name,
            capo=tab.neck.capo,
            run=heard.run,
            second=heard.second if both else None,
            has_second=heard.second is not None,
            separator=heard.separator,
            has_review=bool(edits),
            corrected=corrected and bool(corrections),
            corrections=corrections,
        )

    def strums(self, song: Song, steady: bool = True) -> StrumAnalysis | None:
        found, heard, grid = (
            self._active(song.id, "strums"),
            self._heard(song.id),
            self._grid(song, steady),
        )
        if not (found and heard and grid):
            return None
        run, raw = found
        strokes = find_strokes(RawStrums(raw["scores"], float(raw["frames_per_second"])))
        neck = find_neck(heard.notes, song.tuning, song.capo)
        notes = combine(heard.tab, heard.notes, neck, heard.clean, grid[1])
        reading = read_strums(strokes, [note.onset for note in notes], grid[0])
        return StrumAnalysis(
            strokes=[
                Stroke(time=s.time, direction=s.direction, score=s.score) for s in reading.strokes
            ],
            passages=reading.passages,
            strummed_bars=reading.strummed_bars,
            bars=reading.bars,
            clean=heard.clean,
            run=run,
        )

    def chords(self, song_id: str, level: ChordLevel) -> ChordAnalysis | None:
        if not (found := self._active(song_id, "chords")):
            return None
        run, arrays = found
        raw = RawChords(arrays["scores"], arrays["labels"].tolist(), arrays["boundaries"])
        beats = downbeats = None
        if level != "standard" and (tracked := self._active(song_id, "beats")):
            view = _steady(tracked[1])
            beats, downbeats = view.beats, view.downbeats
        return ChordAnalysis(
            chords=build_chords(raw, level, beats, downbeats),
            level=level,
            raw_count=count_raw(raw),
            run=run,
        )
