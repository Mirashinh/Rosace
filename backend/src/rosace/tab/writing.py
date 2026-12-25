"""Writing an arrangement down as bars of note values."""

from __future__ import annotations

import itertools
from dataclasses import dataclass
from typing import Literal

import numpy as np

from ..schemas import Measure, TabBar, TabBeat, TabNote
from .parts import CHORD, TICKS, Arrangement, Group, Neck
from .rhythm import beat_edges

STRUMMED = 0.04  # seconds from the first string to the last; plucked chords stay below 0.015
IN_ORDER = 0.7  # how well the strings must follow each other, as a correlation

# ticks -> (note value, dots, triplet)
STRAIGHT = {24: (4, 0), 18: (8, 1), 12: (8, 0), 6: (16, 0), 3: (32, 0)}
TRIPLET = {16: (4, 0), 8: (8, 0), 4: (16, 0), 2: (32, 0)}
WHOLE_BEATS = {4: (1, 0), 3: (2, 1), 2: (2, 0), 1: (4, 0)}


def _values(start: int, length: int, triplet: set[int]) -> list[tuple[int, int, int, bool]]:
    """Split a stretch of ticks into note values: (ticks, value, dots, triplet)."""
    out = []
    while length > 0:
        beat, inside = divmod(start, TICKS)
        if inside == 0 and length >= TICKS:
            size = next(n for n in WHOLE_BEATS if n * TICKS <= length)
            ticks, (value, dots), third = size * TICKS, WHOLE_BEATS[size], False
        else:
            room = min(length, TICKS - inside)
            table = TRIPLET if beat in triplet else STRAIGHT
            ticks = next((t for t in table if t <= room), min(table))
            (value, dots), third = table[ticks], beat in triplet
        out.append((ticks, value, dots, third))
        start, length = start + ticks, length - ticks
    return out


def strummed(group: Group) -> Literal["down", "up"] | None:
    """Which way the hand crossed the strings, if it did so slowly enough to be sure.

    Down is from the low strings to the high ones. A fast strum looks like a plucked chord.
    """
    struck = [
        (string, note.struck)
        for note, (string, _) in zip(group.notes, group.positions, strict=True)
        if note.struck is not None
    ]
    if len(struck) < CHORD:
        return None
    strings, times = np.array(struck).T
    if np.ptp(times) < STRUMMED:
        return None
    order = float(np.corrcoef(-strings, times)[0, 1])
    return None if abs(order) < IN_ORDER else "down" if order > 0 else "up"


def write_bars(groups: list[Group], measures: list[Measure], beats: np.ndarray) -> list[TabBar]:
    by_bar: dict[int, list[Group]] = {}
    for group in groups:
        if group.notes:
            by_bar.setdefault(group.bar, []).append(group)

    bars = []
    for index, measure in enumerate(measures):
        edges = beat_edges(measure, beats)
        length = measure.beats * TICKS

        def time(tick: int, edges=edges) -> float:
            return float(np.interp(tick / TICKS, np.arange(len(edges)), edges))

        here = by_bar.get(index, [])
        # Places that only exist in triplets: a third, or a sixth, of a beat.
        triplet = {g.tick // TICKS for g in here if g.tick % 3}
        written: list[TabBeat] = []

        def write(start: int, end: int, group: Group | None, triplet=triplet, out=written) -> None:
            tied = False
            strum = strummed(group) if group else None
            for ticks, value, dots, third in _values(start, end - start, triplet):
                notes = [
                    TabNote(
                        string=s,
                        fret=f,
                        tied=tied,
                        sure=n.sure,
                        review=n.review,
                        time=n.onset,
                        correction=n.correction,
                    )
                    for n, (s, f) in (
                        zip(group.notes, group.positions, strict=True) if group else ()
                    )
                ]
                out.append(
                    TabBeat(
                        start=time(start),
                        value=value,
                        dots=dots,
                        triplet=third,
                        notes=sorted(notes, key=lambda n: n.string),
                        strum=None if tied else strum,
                    )
                )
                start += ticks
                tied = True

        at = 0
        for group, following in itertools.zip_longest(here, here[1:]):
            if group is None:
                break
            write(at, group.tick, None)
            until = following.tick if following else length
            # Only a silence of a whole beat is written as a rest. Shorter ones clutter the
            # page, and a guitarist lets the note ring.
            sounding = max(n.offset for n in group.notes)
            halves = (t for t in range(TICKS // 2, until, TICKS // 2) if t > group.tick)
            clean = (t for t in halves if t % TICKS == 0 or t // TICKS not in triplet)
            end = next((t for t in clean if time(t) >= sounding - 0.04), until)
            end = end if until - end >= TICKS else until
            write(group.tick, end, group)
            at = end
        write(at, length, None)
        bars.append(
            TabBar(
                number=measure.number,
                start=measure.start,
                end=measure.end,
                beats=measure.beats,
                edges=edges.tolist(),
                content=written,
            )
        )
    return bars


@dataclass(frozen=True)
class Tab:
    bars: list[TabBar]
    notes: int
    sure: int
    left_out: int
    neck: Neck


def write_tab(arrangement: Arrangement, measures: list[Measure], beats: np.ndarray) -> Tab:
    notes = [n for g in arrangement.groups for n in g.notes]
    return Tab(
        bars=write_bars(arrangement.groups, measures, beats),
        notes=len(notes),
        sure=sum(n.sure is True for n in notes),
        left_out=arrangement.left_out,
        neck=arrangement.neck,
    )
