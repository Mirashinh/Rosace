"""Content-addressed storage of raw predictions.

The cache key covers everything that can change a result. If any part differs the
key differs, so stale results are impossible and nothing is ever invalidated by
hand. Each run gets its own folder, so re-running keeps the earlier prediction.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from ..config import Settings
from ..db import Database
from ..models.base import AnalysisKind, ModelSpec, RawBeats, RawChords
from ..schemas import BeatAnalysis, ChordAnalysis, ChordLevel, ModelRun, TempoSection
from .chords import build_chords, count_raw
from .measures import build_beats, build_measures, build_tempo, estimate_meter
from .steady import SteadyBeats, steady_beats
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


def save_raw(folder: Path, raw: RawBeats | RawChords) -> None:
    """Called in the worker process."""
    if isinstance(raw, RawBeats):
        arrays = {"beats": raw.beats, "downbeats": raw.downbeats}
        if raw.beat_confidence is not None:
            arrays["beat_confidence"] = raw.beat_confidence
    else:
        arrays = {
            "scores": raw.scores,
            "boundaries": raw.boundaries,
            "labels": np.array(raw.labels),
        }
    extras = {f"extra_{name}": value for name, value in raw.extras.items()}
    np.savez_compressed(folder / "raw.npz", **arrays, **extras)


def _steady(raw: dict[str, np.ndarray]) -> SteadyBeats:
    return steady_beats(
        raw["beats"],
        raw["downbeats"],
        raw.get("beat_confidence"),
        raw.get("extra_downbeat_logits"),
    )


class AnalysisStore:
    def __init__(self, settings: Settings, db: Database):
        self.settings = settings
        self.db = db

    def folder(self, run_id: str) -> Path:
        return self.settings.analysis_dir / run_id

    def find(self, key: str) -> str | None:
        """The latest usable run for this key."""
        with self.db.connect() as db:
            rows = db.execute(
                "SELECT id FROM runs WHERE cache_key = ? ORDER BY created_at DESC", (key,)
            ).fetchall()
        return next((r["id"] for r in rows if (self.folder(r["id"]) / "raw.npz").exists()), None)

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
