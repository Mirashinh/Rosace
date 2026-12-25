"""From raw guitar predictions to a tab somebody can read and play.

A view like the others: the stored predictions are never changed. Three steps:

1. ``combine``: the notes Guitab and MuScriptor hear become one list. A note both hear is sure.
   If the guitar was isolated cleanly, notes that only one model hears are added too. Otherwise
   only sure notes are kept: in a stem with traces of trumpets and strings, most of the others
   were not guitar.
2. ``quantize``: notes that one movement of the hand sounds are one stroke, also if a strum takes
   a moment to cross the strings. Every stroke goes to a place in its beat, in 24ths, so both
   sixteenths and triplets are exact. The detected beats give the grid, so it follows the player.
3. ``choose_positions``: strings and frets for the whole song by beam search. A hand covers four
   frets, moves as little as possible and plays a pitch where it just played it. Guitab's
   probabilities decide where that leaves a choice.

The tuning and the capo are the owner's choice, or guessed. They only decide where a note is
played, so another choice never runs a model again.

The costs are choices, not calibrated values.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from functools import cached_property
from typing import Literal

import numpy as np

from ..models.base import RawNotes, RawTab
from ..models.guitab.vendor.notes import OPEN_PITCH, STRINGS, extract_notes
from ..schemas import Measure, ReviewMark, TabBar, TabBeat, TabNote, TuningChoice, TuningName

STRUCK = 0.45  # how sure Guitab must be of an attack; the model's own setting
STANDARD = OPEN_PITCH
LOWERED: dict[TuningName, tuple[int, ...]] = {  # semitones below standard, high E first
    "standard": (0, 0, 0, 0, 0, 0),
    "drop_d": (0, 0, 0, 0, 0, 2),
    "half_down": (1, 1, 1, 1, 1, 1),
    "whole_down": (2, 2, 2, 2, 2, 2),
    "dadgad": (2, 2, 0, 0, 0, 2),
    "open_g": (2, 0, 0, 0, 2, 2),
    "open_d": (2, 2, 1, 0, 0, 2),
}
LOW_NOTES = 5  # this many below the low E, and one note in a hundred, mean Drop D

SAME_NOTE = 0.05  # seconds between two models hearing one note
ROLLED = 0.2  # and in a slow roll, where one model reports the whole chord at a single moment
STRUMMED = 0.04  # seconds from the first string to the last; plucked chords stay below 0.015
IN_ORDER = 0.7  # how well the strings must follow each other, as a correlation
ONE_MOMENT = 0.015  # MuScriptor starts all notes of a chord together
CHORD = 3  # notes; fewer are plucked rather than strummed
ECHO = 0.1  # the same pitch struck again sooner than this is one note heard twice
LATENESS = 0.008  # MuScriptor is this much earlier than Guitab, on average

TICKS = 24  # per beat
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
ONE_ROLL = 0.95  # of a sixteenth: the longest roll, as a chord may be struck again after that

HIGHEST_FRET = 19
HAND = 3  # frets a hand covers above its index finger without moving
LONGEST_REACH = 5
TRUST = 0.5  # weight of Guitab's probabilities; it knows pitches better than strings
MOVE = 0.5  # per fret the hand travels
STRETCH = 1.5  # per fret beyond what a hand covers
CHANGE = 1.5  # to play a pitch elsewhere than a moment ago
MEMORY = 6.0  # seconds that "a moment ago" lasts
LEAP = 1.5  # to jump along one string while picking, which also silences it
PICKING = 0.6  # seconds between notes of a picked chord
BEAM = 24  # fingerings kept at every step


@dataclass(frozen=True)
class Heard:
    pitch: int
    onset: float
    offset: float
    sure: bool | None  # heard by both models; None when only one model listened
    string: int | None = None  # where Guitab hears it
    review: ReviewMark | None = None  # what an AI review did to it
    correction: int | None = None  # which correction by the owner put it here
    struck: float | None = None  # when this very string was struck, if a model can tell


@dataclass(frozen=True)
class Neck:
    """How the guitar is set up. Frets are counted from the capo, as guitarists do."""

    name: TuningName = "standard"
    capo: int = 0

    def tuned(self, string: int) -> int:
        """The open string without capo."""
        return STANDARD[string] - LOWERED[self.name][string - 1]

    @property
    def lowest(self) -> int:
        return min(self.tuned(string) for string in STRINGS) + self.capo

    def fret(self, pitch: int, string: int) -> int | None:
        fret = pitch - self.tuned(string) - self.capo
        return fret if 0 <= fret <= HIGHEST_FRET - self.capo else None


@dataclass
class Group:
    """Notes struck together."""

    bar: int
    tick: int  # from the start of the bar
    notes: list[Heard]
    positions: list[tuple[int, int]] = field(default_factory=list)  # (string, fret)


# -- 1. which notes ----------------------------------------------------------


def find_neck(other: RawNotes | None, choice: TuningChoice = "auto", capo: int = 0) -> Neck:
    """The chosen tuning, or Drop D if there are low notes that standard tuning does not have.

    Guitab only knows standard tuning, so guessing needs the second opinion. Other tunings
    are not recognised, and neither is a capo.
    """
    if choice != "auto":
        return Neck(choice, capo)
    standard, drop_d = Neck("standard", capo), Neck("drop_d", capo)
    if other is None:
        return standard
    low = other.pitch[other.pitch < standard.lowest]
    enough = len(low) >= max(LOW_NOTES, len(other.pitch) / 100)
    return drop_d if enough and np.percentile(low, 10) >= drop_d.lowest else standard


def _seen(tab: RawTab, note: Heard, neck: Neck) -> dict[tuple[int, int], float]:
    """Guitab's probability of every position of this pitch, just after the note starts.

    Guitab counts frets as if in standard tuning, so it is asked about the pitch on each string.
    On a lowered string some pitches lie below what it knows. Those positions count as much as
    its best other one: it cannot have an opinion about them.
    """
    first = max(int((note.onset - 0.02) * tab.frames_per_second), 0)
    window = tab.frets[first : first + 9]
    seen: dict[tuple[int, int], float | None] = {}
    for column, string in enumerate(STRINGS):
        if (fret := neck.fret(note.pitch, string)) is None:
            continue
        known = note.pitch - STANDARD[string]
        inside = 0 <= known <= 19
        seen[string, fret] = float(window[:, column, known + 1].max(initial=0)) if inside else None
    best = max((p for p in seen.values() if p is not None), default=0.0)
    return {place: best if p is None else p for place, p in seen.items()}


def combine(
    tab: RawTab,
    other: RawNotes | None,
    neck: Neck = Neck(),
    clean: bool = True,
    beats: np.ndarray | None = None,
) -> list[Heard]:
    """``beats`` tell how fast the music is, and so how slowly a chord can be rolled."""
    first = [
        Heard(n["pitch"], n["onset"], n["offset"], None, n["string"], struck=n["onset"])
        for n in extract_notes(
            tab.frets.astype(np.float32), tab.onsets.astype(np.float32), {"onset": STRUCK}
        )
    ]
    if other is None:
        return _without_echoes(first)
    second = [
        Heard(int(p), float(a) + LATENESS, float(b) + LATENESS, None)
        for p, a, b in zip(other.pitch, other.onset, other.offset, strict=True)
    ]

    def slowest(time: float) -> float:
        return max(min(ROLLED, ONE_ROLL * _sixteenth(beats, time)), SAME_NOTE)

    second, rolls = _one_roll_each(second, first, slowest)
    by_pitch: dict[int, list[Heard]] = {}
    for note in second:
        by_pitch.setdefault(note.pitch, []).append(note)

    shared, alone = [], first
    # The closest pairs first. What is left on both sides after that is mostly one note that the
    # models hear at different moments, as in a roll.
    for slowly in (False, True):
        unmatched = []
        for note in alone:
            close = by_pitch.get(note.pitch, [])
            twin = min(close, key=lambda n: abs(n.onset - note.onset), default=None)
            if twin and abs(twin.onset - note.onset) <= (
                slowest(note.onset) if slowly else SAME_NOTE
            ):
                by_pitch[note.pitch] = [n for n in by_pitch[note.pitch] if n is not twin]
                end = max(note.offset, twin.offset)
                # MuScriptor's starts sit closer to the beat, so its timing is used.
                shared.append(
                    Heard(note.pitch, twin.onset, end, True, note.string, struck=note.onset)
                )
            else:
                unmatched.append(replace(note, sure=False))
        alone = unmatched
    # Guitab may hear a string of a roll twice. MuScriptor heard one chord, so it is one.
    chords = [note for note in second if id(note) in rolls]
    alone = [
        note
        for note in alone
        if not any(
            c.pitch == note.pitch and abs(c.onset - note.onset) <= slowest(note.onset)
            for c in chords
        )
    ]
    # Guitab cannot hear below its lowest string, so there MuScriptor is on its own.
    below = [
        n for notes in by_pitch.values() for n in notes if neck.lowest <= n.pitch < STANDARD[6]
    ]
    if not clean:
        return _without_echoes(shared + [replace(note, sure=False) for note in below])
    alone += [replace(note, sure=False) for note in below]
    alone += [
        replace(note, sure=False)
        for notes in by_pitch.values()
        for note in notes
        if note.pitch >= STANDARD[6]
    ]

    return _without_echoes(shared + sorted(alone, key=lambda n: n.onset))


def _one_roll_each(
    second: list[Heard], first: list[Heard], slowest: Callable[[float], float]
) -> tuple[list[Heard], set[int]]:
    """MuScriptor's notes with every chord once, and the ids of those that belong to a chord.

    It reports a chord at one moment, but a slow roll sometimes two or three times in a row. Guitab
    hears strings one by one. If it hears none of them twice, the hand moved only once.
    """
    moments: list[list[Heard]] = []
    for note in second:
        if moments and note.onset - moments[-1][0].onset <= ONE_MOMENT:
            moments[-1].append(note)
        else:
            moments.append([note])

    def pitches(moment: list[Heard]) -> set[int]:
        return {n.pitch for n in moment}

    def struck_once(start: float, end: float, chord: set[int]) -> bool:
        times: dict[int, list[float]] = {}
        for n in first:
            if n.pitch in chord and start - SAME_NOTE <= n.onset <= end + SAME_NOTE:
                times.setdefault(n.pitch, []).append(n.onset)
        return all(max(t) - min(t) <= slowest(t[0]) for t in times.values())

    kept, rolls, i = [], set(), 0
    while i < len(moments):
        run = [moments[i]]
        while i + len(run) < len(moments):
            following = moments[i + len(run)]
            here, there = pitches(run[-1]), pitches(following)
            # Sometimes it begins with only a part of the chord.
            again = len(here) > 1 and len(there) >= CHORD and (here <= there or there <= here)
            near = following[0].onset - run[-1][0].onset <= slowest(following[0].onset)
            if not (again and near and struck_once(run[0][0].onset, following[0].onset, there)):
                break
            run.append(following)
        i += len(run)
        if len(run) == 1:
            notes = run[0]
        else:
            middle = float(np.median([moment[0].onset for moment in run]))
            longest = {}
            for note in itertools.chain(*run):
                end = max(note.offset, longest[note.pitch].offset if note.pitch in longest else 0)
                longest[note.pitch] = replace(note, onset=middle, offset=end)
            notes = list(longest.values())
        kept += notes
        if len(notes) >= CHORD:
            rolls |= {id(note) for note in notes}
    return kept, rolls


def _without_echoes(notes: list[Heard]) -> list[Heard]:
    """Drop repeats too fast to be played. Earlier in the list wins."""
    kept: dict[int, list[Heard]] = {}
    for note in notes:
        same = kept.setdefault(note.pitch, [])
        if all(abs(n.onset - note.onset) >= ECHO for n in same):
            same.append(note)
    return sorted(itertools.chain(*kept.values()), key=lambda n: (n.onset, n.pitch))


# -- 2. when -----------------------------------------------------------------


def beat_edges(measure: Measure, beats: np.ndarray) -> np.ndarray:
    """Start of every beat of a bar, and its end."""
    inside = beats[(beats >= measure.start - 1e-6) & (beats < measure.end - 1e-6)]
    if len(inside) != measure.beats:  # should not happen; spread the beats evenly
        return np.linspace(measure.start, measure.end, measure.beats + 1)
    return np.append(inside, measure.end)


def _sixteenth(beats: np.ndarray | None, time: float) -> float:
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
        return max(min(longest, SHARE * _sixteenth(beats, time)), SHORTEST)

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


# -- 3. where on the neck ----------------------------------------------------


Shape = tuple[tuple[int, int], ...]  # (string, fret) of every note


def _evidence(tab: RawTab, note: Heard, neck: Neck) -> dict[tuple[int, int], float]:
    """Every position of this pitch and what it costs by itself."""
    return {
        (string, fret): -TRUST * float(np.log(max(seen, 0.02))) + 0.03 * fret
        for (string, fret), seen in _seen(tab, note, neck).items()
    }


def _shapes(options: list[dict[tuple[int, int], float]]) -> list[tuple[float, Shape]]:
    """Ways to hold these notes at once, best first, with what each costs by itself."""
    found = []
    for shape in itertools.product(*options):
        if len({string for string, _ in shape}) < len(shape):
            continue
        fretted = [fret for _, fret in shape if fret]
        span = max(fretted) - min(fretted) if fretted else 0
        if span > LONGEST_REACH:
            continue
        cost = sum(option[place] for option, place in zip(options, shape, strict=True))
        found.append((cost + STRETCH * max(span - HAND, 0), shape))
    return sorted(found)[:16]


def _reach(shape: Shape, hand: float | None) -> float | None:
    """Where the index finger goes to play a shape, moving as little as possible."""
    fretted = [fret for _, fret in shape if fret]
    if not fretted:
        return hand  # open strings leave the hand where it is
    if hand is None:
        return float(min(fretted))
    return min(max(hand, max(fretted) - HAND, 1), min(fretted))


@dataclass(frozen=True)
class _Path:
    """One way to play the song up to some moment."""

    cost: float
    hand: float | None  # None until something is fretted
    recent: dict[int, tuple[int, float]]  # pitch -> string and time it was last played
    shape: Shape
    time: float
    before: _Path | None


def _extend(path: _Path, cost: float, shape: Shape, group: Group) -> _Path:
    now = group.notes[0].onset
    hand = _reach(shape, path.hand)
    cost += path.cost
    if hand is not None and path.hand is not None:
        cost += MOVE * abs(hand - path.hand)
    if now - path.time < PICKING:
        frets = dict(path.shape)
        cost += LEAP * sum(abs(fret - frets.get(string, fret)) > HAND for string, fret in shape)
    recent = dict(path.recent)
    for note, (string, _) in zip(group.notes, shape, strict=True):
        last = recent.get(note.pitch)
        if last and last[0] != string:
            cost += CHANGE * max(1 - (now - last[1]) / MEMORY, 0)
        recent[note.pitch] = (string, now)
    return _Path(cost, hand, recent, shape, now, path)


def choose_positions(groups: list[Group], tab: RawTab, neck: Neck) -> int:
    """Fill in ``positions``. Returns how many notes no hand could play."""
    dropped = 0
    paths = [_Path(0.0, None, {}, (), -np.inf, None)]
    played = []
    for group in groups:
        evidence = {id(n): _evidence(tab, n, neck) for n in group.notes}
        playable = [n for n in group.notes if evidence[id(n)]]
        # Keep sure notes first, then the clearest ones.
        playable.sort(key=lambda n: (not n.sure, min(evidence[id(n)].values())))
        playable = playable[:6]
        while playable and not (shapes := _shapes([evidence[id(n)] for n in playable])):
            playable.pop()
        dropped += len(group.notes) - len(playable)
        group.notes = playable
        if not playable:
            continue
        played.append(group)
        grown = [_extend(path, cost, shape, group) for path in paths for cost, shape in shapes]
        # Ways that ended up the same for now differ only in their past: keep the cheapest.
        best: dict[tuple, _Path] = {}
        for path in sorted(grown, key=lambda p: p.cost):
            best.setdefault((path.shape, path.hand), path)
        paths = list(best.values())[:BEAM]

    path: _Path | None = min(paths, key=lambda p: p.cost)
    for group in reversed(played):
        group.positions = list(path.shape)
        path = path.before
    return dropped


# -- writing it down ---------------------------------------------------------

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


@dataclass(frozen=True)
class Arrangement:
    """Which notes, when and where on the neck, before they are written as bars."""

    groups: list[Group]
    left_out: int
    neck: Neck


def arrange(
    tab: RawTab,
    other: RawNotes | None,
    measures: list[Measure],
    beats: np.ndarray,
    clean: bool = True,
    tuning: TuningChoice = "auto",
    capo: int = 0,
) -> Arrangement:
    """``clean``: whether the guitar was isolated well enough to trust a single model.

    Without ``other`` this is what Guitab hears: its notes, on its strings.
    """
    neck = find_neck(other, tuning, capo)
    groups, outside = quantize(combine(tab, other, neck, clean, beats), measures, beats)
    unplayable = choose_positions(groups, tab, neck)
    return Arrangement(groups, outside + unplayable, neck)


def write_tab(arrangement: Arrangement, measures: list[Measure], beats: np.ndarray) -> Tab:
    notes = [n for g in arrangement.groups for n in g.notes]
    return Tab(
        bars=write_bars(arrangement.groups, measures, beats),
        notes=len(notes),
        sure=sum(n.sure is True for n in notes),
        left_out=arrangement.left_out,
        neck=arrangement.neck,
    )


def build_tab(
    tab: RawTab,
    other: RawNotes | None,
    measures: list[Measure],
    beats: np.ndarray,
    clean: bool = True,
    tuning: TuningChoice = "auto",
    capo: int = 0,
) -> Tab:
    return write_tab(arrange(tab, other, measures, beats, clean, tuning, capo), measures, beats)
