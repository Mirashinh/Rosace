"""Where on the neck: strings and frets for the whole song, by beam search.

A hand covers four frets, moves as little as possible and plays a pitch where it just played it.
Guitab's probabilities decide where that leaves a choice. The costs are choices, not calibrated.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass

import numpy as np

from ..models.base import RawTab
from ..models.guitab.vendor.notes import STRINGS
from .parts import STANDARD, Group, Heard, Neck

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

Shape = tuple[tuple[int, int], ...]  # (string, fret) of every note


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
