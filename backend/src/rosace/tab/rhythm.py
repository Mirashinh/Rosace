"""When notes are played: strokes of the hand, and their place in the bar.

Notes that one movement of the hand sounds are one stroke, also if a strum takes a moment to cross
the strings. Every stroke goes to a place in its beat, in 24ths, so both sixteenths and triplets are
exact. The detected beats give the grid, so it follows the player.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, replace
from functools import cached_property

import numpy as np

from ..schemas import Measure
from .parts import TICKS, Group, Heard

STEPS = {4: 0.0, 3: 2.0, 8: 6.0, 6: 8.0}  # places per beat, and what each costs to use
CROWDED = 0.7  # strokes closer than this share of a sixteenth need the finer ones
JITTER = 0.03  # seconds a note may stray from its place without meaning anything
TRIPLET_SONG = 0.2  # share of beats: straight songs of GuitarSet stay below, most swing is above
SHARED = 12.0  # two strokes written on one place
FASTEST = 0.09  # seconds between places; nobody plays finer ones

# A hand that strums crosses the strings one by one, within a moment. That is one stroke.
TOGETHER = 0.05  # seconds from one string to the next
SLOW_ROLL = 0.11  # up to this, notes around a chord belong to its roll
SHARE = 0.5  # of a sixteenth, which neither may exceed: in fast music these are separate notes
SHORTEST = 0.03  # but this close is always together


def beat_edges(measure: Measure, beats: np.ndarray) -> np.ndarray:
    """Start of every beat of a bar, and its end."""
    inside = beats[(beats >= measure.start - 1e-6) & (beats < measure.end - 1e-6)]
    if len(inside) != measure.beats:  # should not happen; spread the beats evenly
        return np.linspace(measure.start, measure.end, measure.beats + 1)
    return np.append(inside, measure.end)


def sixteenth(beats: np.ndarray | None, time: float) -> float:
    """How long a sixteenth lasts at this moment, or a usual one if nobody knows."""
    if beats is None or len(beats) < 2:
        return 0.125
    i = int(np.clip(np.searchsorted(beats, time, side="right"), 1, len(beats) - 1))
    return float(beats[i] - beats[i - 1]) / 4


@dataclass
class Stroke:
    """What one movement of the hand sounds: a note, a chord, or a chord that is strummed."""

    notes: list[Heard]

    @cached_property  # asked for very often, once the strokes are complete
    def onset(self) -> float:
        """Where it is felt: early in a strum. Notes that both models hear are timed better."""
        times = [n.onset for n in self.notes if n.sure] or [n.onset for n in self.notes]
        return float(np.quantile(times, 0.25))


def find_strokes(notes: list[Heard], beats: np.ndarray, by_string: bool = False) -> list[Stroke]:
    """Notes in time order, put together as the hand played them.

    A stroke sounds a pitch once. ``by_string``: if the strings are known, it sounds a string once.
    """

    def same(a: Heard, b: Heard) -> bool:
        return a.string == b.string if by_string else a.pitch == b.pitch

    def limit(longest: float, time: float) -> float:
        return max(min(longest, SHARE * sixteenth(beats, time)), SHORTEST)

    strokes: list[Stroke] = []
    for note in sorted(notes, key=lambda n: n.onset):
        last = strokes[-1].notes if strokes else []
        near = last and note.onset - last[-1].onset <= limit(TOGETHER, note.onset)
        if near and not any(same(n, note) for n in last):
            last.append(note)
        else:
            strokes.append(Stroke([note]))

    joined: list[Stroke] = []
    for stroke in strokes:
        before = joined[-1] if joined else None
        gap = stroke.notes[0].onset - before.notes[-1].onset if before else np.inf
        chord = before and max(len(before.notes), len(stroke.notes)) > 1
        if not (chord and gap <= limit(SLOW_ROLL, stroke.notes[0].onset)):
            joined.append(stroke)
            continue
        again = [(n, o) for n in stroke.notes for o in before.notes if same(n, o)]
        if any(n.sure is not False and o.sure is not False for n, o in again):
            joined.append(stroke)  # really struck twice
            continue
        # The other model heard the same string at another moment of the roll. Keep the better one.
        worse = {id(o) if n.sure else id(n) for n, o in again}
        before.notes = [n for n in before.notes + stroke.notes if id(n) not in worse]
    return joined


def _place(
    strokes: list[Stroke],
    start: float,
    end: float,
    allowed: dict[int, float] = STEPS,
    closed: bool = False,
) -> list[int]:
    """The best place of each stroke within one beat, in ticks up to and including 24.

    Strokes only share a place if the next one is too far away. ``closed``: 24 is taken by the
    beat that follows, or there is none.
    """
    where = np.array([(s.onset - start) / (end - start) for s in strokes])
    crowded = len(strokes) > 4 or bool((np.diff(where) * 4 < CROWDED).any())
    best, chosen = np.inf, []
    for steps, cost in allowed.items():
        if steps > 4 and (not crowded or (end - start) / steps < FASTEST):
            continue
        places = np.arange(steps + (not closed))
        error = (where[:, None] - places / steps) * (end - start) / JITTER
        # Far is bad. Farther still is a little worse, or it would not matter how far.
        error = np.minimum(error**2, 9) + 0.02 * error**2
        # The cheapest way to put every stroke later than the one before, or on the same place.
        total, came_from = error[0], []
        for row in error[1:]:
            earlier = np.append(np.inf, np.minimum.accumulate(total)[:-1])
            shared = total + SHARED
            reached = [int(total[: max(p, 1)].argmin()) for p in range(len(places))]
            came_from.append(np.where(shared < earlier, np.arange(len(places)), reached))
            total = np.minimum(shared, earlier) + row
        if cost + total.min() < best:
            best, place = cost + float(total.min()), int(total.argmin())
            chosen = [place]
            for back in reversed(came_from):
                chosen.append(int(back[chosen[-1]]))
            chosen = [p * (TICKS // steps) for p in reversed(chosen)]
    return chosen


def _allowed_steps(beats: list[tuple[list[Stroke], float, float]]) -> dict[int, float]:
    """Triplets only in songs that really use them."""
    placed = [_place(*beat) for beat in beats]
    inside = [places for places in placed if any(tick % TICKS for tick in places)]
    thirds = sum(any(tick % 3 for tick in places) for places in inside)
    if thirds >= TRIPLET_SONG * len(inside):
        return STEPS
    return {steps: cost for steps, cost in STEPS.items() if steps % 3}


def quantize(
    notes: list[Heard], measures: list[Measure], beats: np.ndarray, by_string: bool = False
) -> tuple[list[Group], int]:
    """Groups in time order, and how many notes lie outside every bar."""
    if measures:  # a song often starts a moment before its first detected beat
        first = measures[0]
        early = first.start - (first.end - first.start) / first.beats / 2
        notes = [
            replace(n, onset=first.start) if early <= n.onset < first.start else n for n in notes
        ]
    strokes = find_strokes(notes, beats, by_string)
    spans = []  # every beat with strokes: bar, beat, its strokes, start, end
    for index, measure in enumerate(measures):
        for beat, (start, end) in enumerate(itertools.pairwise(beat_edges(measure, beats))):
            if here := [s for s in strokes if start <= s.onset < end]:
                spans.append((index, beat, here, start, end))
    allowed = _allowed_steps([span[2:] for span in spans])

    groups: dict[tuple[int, int], Group] = {}
    for span, following in itertools.zip_longest(spans, spans[1:]):
        index, beat, here, start, end = span
        length = measures[index].beats * TICKS
        # Whether something is struck on the next beat itself, so that nothing else can be there.
        ends = index + 1 == len(measures) and beat + 1 == measures[index].beats
        closed = ends or bool(
            following
            and following[3] == end
            and following[2][0].onset - end < (following[4] - end) / 8
        )
        for stroke, inside in zip(here, _place(here, start, end, allowed, closed), strict=True):
            bar, tick = index, beat * TICKS + inside
            if tick == length:  # just before the bar line: it belongs to the 1 that follows
                bar, tick = index + 1, 0
            group = groups.setdefault((bar, tick), Group(bar, tick, []))
            taken = {n.string if by_string else n.pitch for n in group.notes}
            group.notes += [
                n for n in stroke.notes if (n.string if by_string else n.pitch) not in taken
            ]
    placed = sum(len(s.notes) for span in spans for s in span[2])
    return [groups[key] for key in sorted(groups)], sum(len(s.notes) for s in strokes) - placed
