"""From stroke scores to a strumming pattern, only where the guitar is really strummed.

A view like the others: the stored prediction is never changed. Two steps:

1. ``find_strokes``: peaks in the scores, as upstream finds them. A down and an up at the same
   moment are one stroke, and its direction is unknown if their scores are close.
2. ``read_strums``: the model learned from strumming only, so it reports a down stroke for nearly
   every single picked note as well. It gives no sign of this. The notes of the tab do: a
   strum sounds most strings, a pick one or two. Strokes are only shown in passages where
   most of them are full chords.

The limits are choices, not calibrated values.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

import numpy as np

from ..models.base import RawStrums
from ..schemas import Measure, StrumPassage

DOWN, UP = 0, 1
HEARD = 0.3  # upstream's own threshold
SAME_STROKE = 0.05  # seconds between a down and an up that are one movement
UNCLEAR = 0.5  # the direction is unknown if the other one scores more than this share

TOGETHER = 0.06  # seconds around a stroke in which its strings are struck
FULL = {"down": 4, "up": 3, None: 4}  # strings; an up stroke often misses the low ones
MOSTLY = 0.6  # share of the strokes of a bar that must be full
ENOUGH = 6  # full strokes in a passage; fewer may just be plucked chords
EARLY = 0.04  # seconds that a stroke on the 1 may come before the bar line


@dataclass(frozen=True)
class Stroke:
    time: float
    direction: str | None  # "down", "up", or None if unclear
    score: float  # the model's own, for its best guess
    strings: int = 0  # notes heard at that moment


def _peaks(x: np.ndarray) -> np.ndarray:
    n = np.arange(2, len(x) - 2)
    rising = (x[n] >= x[n - 1]) & (x[n - 1] >= x[n - 2])
    falling = (x[n] >= x[n + 1]) & (x[n + 1] >= x[n + 2])
    return n[(x[n] > HEARD) & rising & falling]


def _between_frames(x: np.ndarray, n: int) -> float:
    """The top of the triangle through a peak and its neighbours, in frames."""
    slope = x[n] - min(x[n - 1], x[n + 1])
    return n + float((x[n + 1] - x[n - 1]) / slope / 2) if slope > 0 else float(n)


def find_strokes(raw: RawStrums) -> list[Stroke]:
    scores = raw.scores.astype(np.float64)
    found = sorted(
        (int(n), kind) for kind in range(scores.shape[1]) for n in _peaks(scores[:, kind])
    )
    groups: list[list[tuple[int, int]]] = []
    for peak in found:
        if groups and peak[0] - groups[-1][0][0] <= SAME_STROKE * raw.frames_per_second:
            groups[-1].append(peak)
        else:
            groups.append([peak])

    strokes = []
    for group in groups:
        frame, kind = max(group, key=lambda peak: scores[peak])
        near = scores[max(group[0][0] - 2, 0) : group[-1][0] + 3].max(axis=0)
        best = float(scores[frame, kind])
        clear = kind in (DOWN, UP) and near[DOWN + UP - kind] <= UNCLEAR * best
        time = _between_frames(scores[:, kind], frame) / raw.frames_per_second
        direction = ("down", "up")[kind] if clear else None
        strokes.append(Stroke(max(time, 0.0), direction, best))
    return strokes


@dataclass(frozen=True)
class Strumming:
    strokes: list[Stroke]  # inside the passages only
    passages: list[StrumPassage]
    bars: int  # with any stroke at all
    strummed_bars: int


def read_strums(
    strokes: list[Stroke], onsets: Sequence[float], measures: list[Measure]
) -> Strumming:
    """``onsets``: when each note of the guitar starts, from the models that make the tab."""
    starts = np.sort(np.asarray(onsets, dtype=float))
    counted = [
        replace(
            s,
            strings=int(
                np.diff(np.searchsorted(starts, [s.time - TOGETHER, s.time + TOGETHER]))[0]
            ),
        )
        for s in strokes
    ]
    bars = [[s for s in counted if m.start - EARLY <= s.time < m.end - EARLY] for m in measures]

    def full(bar: list[Stroke]) -> int:
        return sum(s.strings >= FULL[s.direction] for s in bar)

    passages, shown = [], []
    at = 0
    while at < len(bars):
        end = at
        while end < len(bars) and bars[end] and full(bars[end]) >= MOSTLY * len(bars[end]):
            end += 1
        if sum(full(bar) for bar in bars[at:end]) >= ENOUGH:
            first, last = measures[at], measures[end - 1]
            passages.append(
                StrumPassage(
                    start=first.start,
                    end=last.end,
                    first_bar=first.number,
                    last_bar=last.number,
                )
            )
            shown += [stroke for bar in bars[at:end] for stroke in bar]
        at = max(end, at + 1)
    return Strumming(
        strokes=shown,
        passages=passages,
        bars=sum(bool(bar) for bar in bars),
        strummed_bars=sum(p.last_bar - p.first_bar + 1 for p in passages),
    )
