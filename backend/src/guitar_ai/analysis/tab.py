"""From raw guitar predictions to a tab somebody can read and play.

A view like the others: the stored predictions are never changed. Three steps:

1. ``combine``: the notes Guitab and MuScriptor hear become one list. A note both hear is sure.
   One that only MuScriptor hears needs at least a trace in Guitab's probabilities; without that
   rule, sounds of other instruments left in the stem became guitar notes.
2. ``quantize``: every note goes to a place in its beat, in 24ths, so both sixteenths and
   triplets are exact. The detected beats give the grid, so it follows the player.
3. ``choose_positions``: strings and frets for the whole song by dynamic programming. Guitab's
   own probabilities count most, then what a hand can reach and how far it must move.

The costs are choices, not calibrated values.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field, replace

import numpy as np

from ..models.base import RawNotes, RawTab
from ..models.guitab.vendor.notes import OPEN_PITCH, STRINGS, extract_notes
from ..schemas import Measure, TabBar, TabBeat, TabNote

STRUCK = 0.45  # how sure Guitab must be of an attack; the model's own setting
TRACE = 0.2  # what Guitab must at least see of a note that only MuScriptor hears
STANDARD = OPEN_PITCH
DROP_D = {**OPEN_PITCH, 6: OPEN_PITCH[6] - 2}
LOW_NOTES = 5  # this many below the low E, and one note in a hundred, mean Drop D

SAME_NOTE = 0.05  # seconds between two models hearing one note
ECHO = 0.1  # the same pitch struck again sooner than this is one note heard twice
LATENESS = 0.008  # MuScriptor is this much earlier than Guitab, on average

TICKS = 24  # per beat
STEPS = {4: 0.0, 3: 2.0, 8: 6.0, 6: 8.0}  # places per beat, and what each costs to use
JITTER = 0.03  # seconds a note may stray from its place without meaning anything
CRUSHED = 6.0  # two notes clearly apart that would land on one place
APART = 0.06
FASTEST = 0.09  # seconds between places; finer ones would split a strum into separate notes

HIGHEST_FRET = 19
REACH = 4  # frets a hand spans comfortably
LONGEST_REACH = 6


@dataclass(frozen=True)
class Heard:
    pitch: int
    onset: float
    offset: float
    sure: bool | None  # heard by both models; None when only one model listened


@dataclass
class Group:
    """Notes struck together."""

    bar: int
    tick: int  # from the start of the bar
    notes: list[Heard]
    positions: list[tuple[int, int]] = field(default_factory=list)  # (string, fret)


# -- 1. which notes ----------------------------------------------------------


def find_tuning(other: RawNotes | None) -> dict[int, int]:
    """Drop D if there are low Ds that a guitar in standard tuning does not have.

    Guitab only knows standard tuning, so this needs the second opinion. Other tunings
    are not recognised.
    """
    if other is None:
        return STANDARD
    low = other.pitch[other.pitch < STANDARD[6]]
    enough = len(low) >= max(LOW_NOTES, len(other.pitch) / 100)
    return DROP_D if enough and np.percentile(low, 10) >= DROP_D[6] else STANDARD


def _seen(tab: RawTab, note: Heard, tuning: dict[int, int]) -> dict[tuple[int, int], float]:
    """Guitab's probability of every position of this pitch, just after the note starts."""

    def probability(column: int, string: int) -> float:
        # Guitab counts frets as if in standard tuning.
        fret = note.pitch - STANDARD[string]
        return float(window[:, column, fret + 1].max(initial=0)) if 0 <= fret <= 19 else 0.0

    first = max(int((note.onset - 0.02) * tab.frames_per_second), 0)
    window = tab.frets[first : first + 9]
    return {
        (string, note.pitch - tuning[string]): probability(column, string)
        for column, string in enumerate(STRINGS)
        if 0 <= note.pitch - tuning[string] <= HIGHEST_FRET
    }


def combine(tab: RawTab, other: RawNotes | None, tuning: dict[int, int] = STANDARD) -> list[Heard]:
    first = [
        Heard(n["pitch"], n["onset"], n["offset"], None)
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
    by_pitch: dict[int, list[Heard]] = {}
    for note in second:
        by_pitch.setdefault(note.pitch, []).append(note)

    shared, alone = [], []
    for note in first:
        close = by_pitch.get(note.pitch, [])
        twin = min(close, key=lambda n: abs(n.onset - note.onset), default=None)
        if twin and abs(twin.onset - note.onset) <= SAME_NOTE:
            close.remove(twin)
            end = max(note.offset, twin.offset)
            # MuScriptor's starts sit closer to the beat, so its timing is used.
            shared.append(Heard(note.pitch, twin.onset, end, True))
        else:
            alone.append(replace(note, sure=False))
    alone += [
        replace(note, sure=False)
        for notes in by_pitch.values()
        for note in notes
        # Guitab cannot see anything below its lowest string.
        if tuning[6] <= note.pitch < STANDARD[6]
        or max(_seen(tab, note, tuning).values(), default=0) >= TRACE
    ]

    return _without_echoes(shared + sorted(alone, key=lambda n: n.onset))


def _without_echoes(notes: list[Heard]) -> list[Heard]:
    """Drop repeats too fast to be played. Earlier in the list wins."""
    kept: dict[int, list[Heard]] = {}
    for note in notes:
        same = kept.setdefault(note.pitch, [])
        if all(abs(n.onset - note.onset) >= ECHO for n in same):
            same.append(note)
    return sorted(itertools.chain(*kept.values()), key=lambda n: (n.onset, n.pitch))


# -- 2. when -----------------------------------------------------------------


def _beat_edges(measure: Measure, beats: np.ndarray) -> np.ndarray:
    """Start of every beat of a bar, and its end."""
    inside = beats[(beats >= measure.start - 1e-6) & (beats < measure.end - 1e-6)]
    if len(inside) != measure.beats:  # should not happen; spread the beats evenly
        return np.linspace(measure.start, measure.end, measure.beats + 1)
    return np.append(inside, measure.end)


def _place(notes: list[Heard], start: float, end: float) -> dict[int, int]:
    """The best place of each note within one beat: index -> ticks, up to and including 24."""
    where = np.array([(n.onset - start) / (end - start) for n in notes])
    onsets = np.array([n.onset for n in notes])
    best, chosen = np.inf, np.zeros(len(notes), int)
    for steps, cost in STEPS.items():
        if steps > 4 and (end - start) / steps < FASTEST:
            continue
        places = np.clip(np.round(where * steps), 0, steps).astype(int)
        error = (where - places / steps) * (end - start) / JITTER
        cost += float(np.minimum(error**2, 9).sum())
        for place in set(places.tolist()):
            here = onsets[places == place]
            cost += CRUSHED * (here.max() - here.min() > APART)
        if cost < best:
            best, chosen = cost, places * (TICKS // steps)
    return dict(enumerate(chosen.tolist()))


def quantize(
    notes: list[Heard], measures: list[Measure], beats: np.ndarray
) -> tuple[list[Group], int]:
    """Groups in time order, and how many notes lie outside every bar."""
    groups: dict[tuple[int, int], Group] = {}
    placed = 0
    for index, measure in enumerate(measures):
        edges = _beat_edges(measure, beats)
        # A note just before the bar line belongs to the 1 that follows.
        for beat, (start, end) in enumerate(itertools.pairwise(edges)):
            here = [n for n in notes if start <= n.onset < end]
            placed += len(here)
            if not here:
                continue
            for i, tick in _place(here, start, end).items():
                bar, tick = index, beat * TICKS + tick
                if tick == measure.beats * TICKS and index + 1 < len(measures):
                    bar, tick = index + 1, 0
                tick = min(tick, measure.beats * TICKS - TICKS // 4) if bar == index else tick
                group = groups.setdefault((bar, tick), Group(bar, tick, []))
                same = [n for n in group.notes if n.pitch == here[i].pitch]
                if not same:
                    group.notes.append(here[i])
                elif here[i].sure and not same[0].sure:
                    group.notes[group.notes.index(same[0])] = here[i]
    return [groups[key] for key in sorted(groups)], len(notes) - placed


# -- 3. where on the neck ----------------------------------------------------


def _evidence(tab: RawTab, note: Heard, tuning: dict[int, int]) -> dict[tuple[int, int], float]:
    """Every position of this pitch and what it costs."""
    return {
        (string, fret): -float(np.log(max(seen, 0.02))) + 0.04 * fret
        for (string, fret), seen in _seen(tab, note, tuning).items()
    }


def _shapes(options: list[dict[tuple[int, int], float]]) -> list[tuple[float, tuple]]:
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
        found.append((cost + 1.5 * max(span - REACH, 0) + 0.1 * span, shape))
    return sorted(found)[:30]


def _hand(shape: tuple) -> float | None:
    fretted = [fret for _, fret in shape if fret]
    return min(fretted) if fretted else None  # open strings leave the hand where it is


def choose_positions(groups: list[Group], tab: RawTab, tuning: dict[int, int] = STANDARD) -> int:
    """Fill in ``positions``. Returns how many notes no hand could play."""
    dropped = 0
    steps = []
    for group in groups:
        evidence = {id(n): _evidence(tab, n, tuning) for n in group.notes}
        playable = [n for n in group.notes if evidence[id(n)]]
        # Keep sure notes first, then the clearest ones.
        playable.sort(key=lambda n: (not n.sure, min(evidence[id(n)].values())))
        playable = playable[:6]
        while playable and not (shapes := _shapes([evidence[id(n)] for n in playable])):
            playable.pop()
        dropped += len(group.notes) - len(playable)
        group.notes = playable
        if playable:
            steps.append((group, shapes))
    if not steps:
        return dropped

    # Viterbi: each state is a shape together with where it leaves the hand.
    states = [(cost, _hand(shape), None) for cost, shape in steps[0][1]]
    history = [states]
    for _, shapes in steps[1:]:
        states = []
        for cost, shape in shapes:
            hand = _hand(shape)

            def reach(j: int, hand=hand) -> float:
                before, at, _ = history[-1][j]
                return before + (0.12 * abs(hand - at) if hand is not None and at else 0.0)

            j = min(range(len(history[-1])), key=reach)
            at = hand if hand is not None else history[-1][j][1]
            states.append((cost + reach(j), at, j))
        history.append(states)

    k = min(range(len(states)), key=lambda i: states[i][0])
    for (group, shapes), row in zip(reversed(steps), reversed(history), strict=True):
        group.positions = list(shapes[k][1])
        k = row[k][2]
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


def write_bars(groups: list[Group], measures: list[Measure], beats: np.ndarray) -> list[TabBar]:
    by_bar: dict[int, list[Group]] = {}
    for group in groups:
        if group.notes:
            by_bar.setdefault(group.bar, []).append(group)

    bars = []
    for index, measure in enumerate(measures):
        edges = _beat_edges(measure, beats)
        length = measure.beats * TICKS

        def time(tick: int, edges=edges) -> float:
            return float(np.interp(tick / TICKS, np.arange(len(edges)), edges))

        here = by_bar.get(index, [])
        # Places that only exist in triplets: a third, or a sixth, of a beat.
        triplet = {g.tick // TICKS for g in here if g.tick % 3}
        written: list[TabBeat] = []

        def write(start: int, end: int, group: Group | None, triplet=triplet, out=written) -> None:
            tied = False
            for ticks, value, dots, third in _values(start, end - start, triplet):
                notes = [
                    TabNote(string=s, fret=f, tied=tied, sure=n.sure)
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
            # A note that stops well before the next one is followed by a rest.
            sounding = max(n.offset for n in group.notes)
            halves = (t for t in range(TICKS // 2, until, TICKS // 2) if t > group.tick)
            clean = (t for t in halves if t % TICKS == 0 or t // TICKS not in triplet)
            end = next((t for t in clean if time(t) >= sounding - 0.04), until)
            write(group.tick, end, group)
            at = end
        write(at, length, None)
        bars.append(
            TabBar(
                number=measure.number,
                start=measure.start,
                end=measure.end,
                beats=measure.beats,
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
    tuning: dict[int, int]


def build_tab(
    tab: RawTab, other: RawNotes | None, measures: list[Measure], beats: np.ndarray
) -> Tab:
    tuning = find_tuning(other)
    groups, outside = quantize(combine(tab, other, tuning), measures, beats)
    unplayable = choose_positions(groups, tab, tuning)
    notes = [n for g in groups for n in g.notes]
    return Tab(
        bars=write_bars(groups, measures, beats),
        notes=len(notes),
        sure=sum(n.sure is True for n in notes),
        left_out=outside + unplayable,
        tuning=tuning,
    )
