"""What the owner knows better than the models.

A correction says what sounds at one moment of the recording: not this pitch, but that one, on that
string. It is kept in seconds and pitches, not as a place in one version of the tab. So it still
holds after another tuning, other beats or a new separation, and it has the last word over the
models and over an AI review. The predictions and the draft are never changed.
"""

from __future__ import annotations

import time
from dataclasses import replace

import numpy as np
from pydantic import TypeAdapter

from ..db import Database
from ..schemas import Correction, Measure
from .parts import TICKS, Group, Heard, Neck
from .rhythm import beat_edges

SAME = 0.06  # seconds between a corrected note and the same note in another draft
EXACT = 0.002  # seconds; a note that was put on a place, not just near one
ONE_COLUMN = 0.025  # closer than this to a column, a note belongs in it
SIXTEENTH, SIXTH = TICKS // 4, TICKS // 6

_LIST = TypeAdapter(list[Correction])


class Corrections:
    """The corrections of every song, in the database."""

    def __init__(self, db: Database):
        self._db = db

    def of(self, song_id: str) -> list[Correction]:
        with self._db.connect() as db:
            row = db.execute(
                "SELECT notes FROM corrections WHERE song_id = ?", (song_id,)
            ).fetchone()
        return _LIST.validate_json(row["notes"]) if row else []

    def save(self, song_id: str, corrections: list[Correction]) -> None:
        with self._db.connect() as db:
            db.execute(
                "INSERT INTO corrections (song_id, notes, updated_at) VALUES (?,?,?)"
                " ON CONFLICT (song_id) DO UPDATE"
                " SET notes = excluded.notes, updated_at = excluded.updated_at",
                (song_id, _LIST.dump_json(corrections).decode(), time.time()),
            )


def correct(
    groups: list[Group],
    corrections: list[Correction],
    neck: Neck,
    measures: list[Measure],
    beats: np.ndarray,
) -> tuple[list[Group], int]:
    """New groups with the corrections in them, and how many corrected notes have no place here."""
    made = {(g.bar, g.tick): Group(g.bar, g.tick, list(g.notes), list(g.positions)) for g in groups}
    # First take away every note that is corrected: two of them may trade places.
    found: list[tuple[tuple[int, int], Heard] | None] = []
    for correction in corrections:
        found.append(_take(made, correction))

    lost = 0
    for number, (correction, original) in enumerate(zip(corrections, found, strict=True)):
        if correction.to_pitch is None:
            continue
        if original and correction.to_time is None:
            place = original[0]
        else:
            moment = correction.time if correction.to_time is None else correction.to_time
            place = _place(made, moment, measures, beats)
        if place is None:
            lost += 1
            continue
        group = made.setdefault(place, Group(*place, []))
        taken = {string for (string, _), n in _pairs(group) if n.correction is not None}
        position = _position(correction, neck, taken)
        if position is None:
            lost += 1
            continue
        # A string sounds one note at a time, and the owner knows which.
        kept = [(p, n) for p, n in _pairs(group) if p[0] != position[0]]
        group.positions = [p for p, _ in kept] + [position]
        group.notes = [n for _, n in kept] + [_note(correction, number, original, group)]
    return [made[place] for place in sorted(made) if made[place].notes], lost


def _pairs(group: Group) -> list[tuple[tuple[int, int], Heard]]:
    return list(zip(group.positions, group.notes, strict=True))


def _take(made: dict, correction: Correction) -> tuple[tuple[int, int], Heard] | None:
    """Remove the note that was wrong. None if this draft does not have it."""
    if correction.pitch is None:
        return None
    near = [
        (abs(note.onset - correction.time), place, i)
        for place, group in made.items()
        for i, note in enumerate(group.notes)
        if note.pitch == correction.pitch and abs(note.onset - correction.time) <= SAME
    ]
    if not near:
        return None
    _, place, i = min(near)
    group = made[place]
    group.positions.pop(i)
    return place, group.notes.pop(i)


def _place(
    made: dict, moment: float, measures: list[Measure], beats: np.ndarray
) -> tuple[int, int] | None:
    """Bar and tick for a moment: an existing column, or a place that can be written."""
    bar = next((i for i, m in enumerate(measures) if m.start - 1e-6 <= moment < m.end), None)
    if bar is None:
        return None
    edges = beat_edges(measures[bar], beats)
    length = measures[bar].beats * TICKS

    def when(tick: int) -> float:
        return float(np.interp(tick / TICKS, np.arange(len(edges)), edges))

    columns = [tick for (b, tick), group in made.items() if b == bar and group.notes]
    beat = min(int(np.searchsorted(edges, moment + 1e-6, side="right")) - 1, len(edges) - 2)
    # Sixteenths and triplets cannot share a beat, so a new note follows what is there.
    triplet = any(tick // TICKS == beat and tick % 3 for tick in columns)
    step = SIXTH if triplet else SIXTEENTH
    free = [t for t in range(beat * TICKS, (beat + 1) * TICKS + 1, step) if t < length]
    # A copied bar brings its own triplets and short notes, which fit if the beat has no others.
    inside = [tick for tick in columns if tick // TICKS == beat]
    free += [
        t
        for t in range(beat * TICKS, (beat + 1) * TICKS)
        if abs(when(t) - moment) <= EXACT
        and any(all(tick % unit == 0 for tick in [*inside, t]) for unit in (3, 4))
    ]
    best = min(free + columns, key=lambda tick: abs(when(tick) - moment))
    if best not in columns and columns:
        closest = min(columns, key=lambda tick: abs(when(tick) - moment))
        if abs(when(closest) - moment) <= ONE_COLUMN:
            best = closest
    return bar, best


def _position(correction: Correction, neck: Neck, taken: set[int]) -> tuple[int, int] | None:
    """The string the owner chose. In a tuning where that is impossible, the lowest free fret."""
    options = {
        string: fret
        for string in range(1, 7)
        if string not in taken and (fret := neck.fret(correction.to_pitch, string)) is not None
    }
    if correction.to_string in options:
        return correction.to_string, options[correction.to_string]
    return min(options.items(), key=lambda option: option[1], default=None)


def _note(
    correction: Correction,
    number: int,
    original: tuple[tuple[int, int], Heard] | None,
    group: Group,
) -> Heard:
    if original:
        note = original[1]
        later = 0.0 if correction.to_time is None else correction.to_time - note.onset
        return replace(
            note,
            pitch=correction.to_pitch,
            offset=note.offset + later,
            struck=note.struck if correction.to_time is None else None,
            review=None,
            correction=number,
        )
    # No model heard it here, so its length is unknown: it rings as long as its neighbours do.
    end = max((n.offset for n in group.notes), default=float("inf"))
    return Heard(correction.to_pitch, correction.time, end, None, correction=number)
