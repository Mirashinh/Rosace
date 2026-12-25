"""From raw guitar predictions to a tab somebody can read and play.

A view like the others: the stored predictions are never changed. Three steps:

1. ``combine``: the notes Guitab and MuScriptor hear become one list. A note both hear is sure.
   If the guitar was isolated cleanly, notes that only one model hears are added too. Otherwise
   only sure notes are kept: in a stem with traces of trumpets and strings, most of the others
   were not guitar.
2. ``quantize``: every note goes to a place in its beat, in 24ths, so both sixteenths and
   triplets are exact. The detected beats give the grid, so it follows the player.
3. ``choose_positions``: strings and frets for the whole song by beam search. A hand covers four
   frets, moves as little as possible and plays a pitch where it just played it. Guitab's
   probabilities decide where that leaves a choice.

The tuning and the capo are the owner's choice, or guessed. They only decide where a note is
played, so another choice never runs a model again.

The costs are choices, not calibrated values.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field, replace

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
ECHO = 0.1  # the same pitch struck again sooner than this is one note heard twice
LATENESS = 0.008  # MuScriptor is this much earlier than Guitab, on average

TICKS = 24  # per beat
STEPS = {4: 0.0, 3: 2.0, 8: 6.0, 6: 8.0}  # places per beat, and what each costs to use
JITTER = 0.03  # seconds a note may stray from its place without meaning anything
TRIPLET_SONG = 0.1  # below this share of beats, a triplet is a wobble in the timing
CRUSHED = 6.0  # two notes clearly apart that would land on one place
APART = 0.06
FASTEST = 0.09  # seconds between places; finer ones would split a strum into separate notes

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
) -> list[Heard]:
    first = [
        Heard(n["pitch"], n["onset"], n["offset"], None, n["string"])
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
            shared.append(Heard(note.pitch, twin.onset, end, True, note.string))
        else:
            alone.append(replace(note, sure=False))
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


def _place(
    notes: list[Heard], start: float, end: float, allowed: dict[int, float] = STEPS
) -> list[int]:
    """The best place of each note within one beat, in ticks up to and including 24."""
    where = np.array([(n.onset - start) / (end - start) for n in notes])
    onsets = np.array([n.onset for n in notes])
    best, chosen = np.inf, np.zeros(len(notes), int)
    for steps, cost in allowed.items():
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
    return chosen.tolist()


def _allowed_steps(beats: list[tuple[list[Heard], float, float]]) -> dict[int, float]:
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
    """Groups in time order, and how many notes lie outside every bar.

    One place holds a pitch once. ``by_string``: if the strings are known, it holds a string once.
    """
    if measures:  # a song often starts a moment before its first detected beat
        first = measures[0]
        early = first.start - (first.end - first.start) / first.beats / 2
        notes = [
            replace(n, onset=first.start) if early <= n.onset < first.start else n for n in notes
        ]
    spans = []  # every beat with notes: bar, beat, its notes, start, end
    for index, measure in enumerate(measures):
        for beat, (start, end) in enumerate(itertools.pairwise(beat_edges(measure, beats))):
            if here := [n for n in notes if start <= n.onset < end]:
                spans.append((index, beat, here, start, end))
    allowed = _allowed_steps([span[2:] for span in spans])

    groups: dict[tuple[int, int], Group] = {}
    for index, beat, here, start, end in spans:
        length = measures[index].beats * TICKS
        for note, inside in zip(here, _place(here, start, end, allowed), strict=True):
            bar, tick = index, beat * TICKS + inside
            if tick == length:  # just before the bar line: it belongs to the 1 that follows
                last = index + 1 == len(measures)
                bar, tick = (index, length - TICKS // 4) if last else (index + 1, 0)
            group = groups.setdefault((bar, tick), Group(bar, tick, []))
            same = next(
                (
                    n
                    for n in group.notes
                    if (n.string == note.string if by_string else n.pitch == note.pitch)
                ),
                None,
            )
            if same is None:
                group.notes.append(note)
            elif note.sure and not same.sure:
                group.notes[group.notes.index(same)] = note
    placed = sum(len(span[2]) for span in spans)
    return [groups[key] for key in sorted(groups)], len(notes) - placed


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
    groups, outside = quantize(combine(tab, other, neck, clean), measures, beats)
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
