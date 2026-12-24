"""A tempo map: the even pulse behind the detected beats, section by section.

Detected beats wobble, because of the model's 20 ms grid and because people do.
Inside a section the pulse is exactly even, or speeds up or slows down smoothly.
A new section starts only where that explains the beats much better, so a real
change of tempo is followed and a wobble is not. Like the other views it is
computed on request, and the detected beats are never changed.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .steady import PAUSE

WOBBLE = 0.03  # seconds a beat may stray from the pulse without meaning anything
NEW_SECTION = 40.0  # what a section must save, in squared wobbles summed over its beats
SLOPE = 60.0  # what a gradual change of tempo must save over an even one
SHORTEST_SECTION = 16  # beats


@dataclass(frozen=True)
class Section:
    start: float
    end: float
    start_bpm: float
    end_bpm: float


def even_pulse(beats: np.ndarray, downbeats: np.ndarray) -> tuple[np.ndarray, list[Section]]:
    """Evened beat times, and the sections they belong to.

    Beats skipped inside a passage are added, so the pulse never misses one. It
    stops during long pauses.
    """
    if len(beats) < 2:
        return beats, []
    pulse, sections = [], []
    for block in _without_gaps(beats):
        times, found = _fit_block(block, downbeats)
        pulse.append(times)
        sections += found
    return np.concatenate(pulse), sections


def _without_gaps(beats: np.ndarray) -> list[np.ndarray]:
    """Split at pauses and fill smaller gaps, so that every step is one beat."""
    gaps = np.diff(beats)
    blocks, current = [], [beats[0]]
    for i, gap in enumerate(gaps):
        usual = np.median(gaps[max(0, i - 8) : i + 9])
        if gap > PAUSE * usual:
            blocks.append(np.array(current))
            current = [beats[i + 1]]
        else:
            steps = max(round(gap / usual), 1)
            current += list(np.linspace(beats[i], beats[i + 1], steps + 1)[1:])
    return [*blocks, np.array(current)]


def _fit_block(times: np.ndarray, downbeats: np.ndarray) -> tuple[np.ndarray, list[Section]]:
    if len(times) < SHORTEST_SECTION:
        # Too short to know what is wobble and what is meant.
        if len(times) < 2:
            return times, []
        bpm = 60 / float(np.diff(times).mean())
        return times, [Section(float(times[0]), float(times[-1]), bpm, bpm)]

    bars = [i for i in range(len(times)) if np.abs(downbeats - times[i]).min(initial=1) < 0.01]
    edges = _best_sections(times, sorted({0, *bars, len(times) - 1}))
    even = _join(times, edges)
    if np.diff(even).min() <= 0:  # cannot happen with sensible beats
        even = times
    sections = []
    for (a, _), (b, _) in zip(edges, edges[1:], strict=False):
        first, last = even[a + 1] - even[a], even[b] - even[b - 1]
        sections.append(Section(float(even[a]), float(even[b]), 60 / first, 60 / last))
    return even, sections


def _best_sections(times: np.ndarray, places: list[int]) -> list[tuple[int, bool]]:
    """Where sections start, and whether each is gradual, by dynamic programming."""
    index = np.arange(len(times), dtype=float)
    sums = [np.concatenate([[0], np.cumsum(v)]) for v in (times, times**2, index * times)]
    sums.append(np.concatenate([[0], np.cumsum(index**2 * times)]))
    places_array = np.array(places)
    best = np.full(len(places), np.inf)
    best[0] = 0.0
    came_from = [(0, False)] * len(places)
    for j in range(1, len(places)):
        starts = places_array[:j]
        enough = places[j] - starts >= SHORTEST_SECTION
        enough[0] = True  # the first section may be short
        even, gradual = _misfit(sums, starts, places[j])
        costs = np.minimum(even, gradual + SLOPE) + NEW_SECTION + best[:j]
        costs[~enough] = np.inf
        k = int(costs.argmin())
        best[j], came_from[j] = costs[k], (k, bool(gradual[k] + SLOPE < even[k]))
    path, j = [(places[-1], False)], len(places) - 1
    while j > 0:
        k, is_gradual = came_from[j]
        path.append((places[k], is_gradual))
        j = k
    return path[::-1]


def _misfit(sums, a: np.ndarray, b: int) -> tuple[np.ndarray, np.ndarray]:
    """Squared error, in wobbles, of an even and of a gradual pulse from beats a to b."""
    t, tt, it, iit = (s[b + 1] - s[a] for s in sums)
    n = b - a + 1.0
    middle = (a + b) / 2
    spread = n * (n**2 - 1) / 12
    along = it - middle * t
    even = tt - t**2 / n - along**2 / spread
    # The part of a parabola that a straight line cannot explain.
    bend = iit - 2 * middle * it + middle**2 * t - (n**2 - 1) / 12 * t
    size = np.maximum(n * (n**2 - 1) * (n**2 - 4) / 180, 1e-9)
    gradual = np.where(n > 3, even - bend**2 / size, even)
    return np.maximum(even, 0) / WOBBLE**2, np.maximum(gradual, 0) / WOBBLE**2


def _join(times: np.ndarray, edges: list[tuple[int, bool]]) -> np.ndarray:
    """Fit all sections together, so the pulse has no jump where they meet."""
    pieces = [(a, b, 3 if g else 2) for (a, g), (b, _) in zip(edges, edges[1:], strict=False)]
    width = sum(size for *_, size in pieces)
    rows, targets, column, bases = [], [], 0, []
    for a, b, size in pieces:
        x = (np.arange(a, b + 1) - a) / (b - a)
        basis = np.zeros((len(x), width))
        basis[:, column : column + size] = np.stack([x**p for p in range(size)], axis=1)
        bases.append(basis)
        rows.append(basis)
        targets.append(times[a : b + 1])
        column += size
    for left, right in zip(bases, bases[1:], strict=False):
        rows.append((left[-1:] - right[:1]) * 1e4)
        targets.append(np.zeros(1))
    solution = np.linalg.lstsq(np.concatenate(rows), np.concatenate(targets), rcond=None)[0]
    even = np.empty(len(times))
    for (a, b, _), basis in zip(pieces, bases, strict=True):
        even[a : b + 1] = basis @ solution
    return even
