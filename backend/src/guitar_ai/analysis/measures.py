"""From raw beats and downbeats to measures, meter and tempo.

Nothing here assumes 4/4 or a steady tempo. A measure is simply the span between
two detected downbeats, however many beats it holds.
"""

from __future__ import annotations

from collections import Counter

import numpy as np

from ..schemas import BeatEvent, Measure, TempoMap, TempoPoint

MIN_BEAT_GAP = 0.1  # seconds; closer than this cannot be two beats (600 BPM)
TEMPO_WINDOW = 8  # beats
VARIES_ABOVE = 0.06  # relative spread of local tempo


def build_beats(
    beats: np.ndarray, downbeats: np.ndarray, confidence: np.ndarray | None
) -> list[BeatEvent]:
    down = {int(np.abs(beats - d).argmin()) for d in downbeats} if len(beats) else set()
    events, position = [], None
    for i, time in enumerate(beats):
        if i in down:
            position = 1
        elif position is not None:
            position += 1
        events.append(
            BeatEvent(
                time=float(time),
                position=position,
                confidence=None
                if confidence is None or np.isnan(confidence[i])
                else float(confidence[i]),
            )
        )
    return events


def build_measures(beats: list[BeatEvent], duration: float) -> list[Measure]:
    starts = [i for i, beat in enumerate(beats) if beat.position == 1]
    if not starts:
        return []
    measures = []
    if starts[0] > 0:  # beats before the first downbeat form a pickup
        first, down = beats[0], beats[starts[0]]
        measures.append(Measure(number=0, start=first.time, end=down.time, beats=starts[0]))
    for number, (i, j) in enumerate(zip(starts, starts[1:] + [len(beats)], strict=True), start=1):
        if j < len(beats):
            end = beats[j].time
        else:  # the last measure has no closing downbeat: extend by one beat
            step = beats[-1].time - beats[-2].time if len(beats) > 1 else 0.0
            end = min(beats[-1].time + step, duration)
        if end > beats[i].time:
            measures.append(Measure(number=number, start=beats[i].time, end=end, beats=j - i))
    return measures


def estimate_meter(measures: list[Measure]) -> tuple[int | None, float | None]:
    """The most common beat count, and how many full measures agree with it."""
    full = [m.beats for m in measures if m.number > 0][:-1]  # the last one may be cut short
    if len(full) < 2:
        return None, None
    count, votes = Counter(full).most_common(1)[0]
    return count, votes / len(full)


def _typical_gap(gaps: np.ndarray) -> float | None:
    """Average of the gaps close to the median.

    Models report beats on a coarse grid (20 ms for Beat This!), so the median
    alone is rounded: 96 BPM would read as 97. Averaging recovers the precision,
    while staying close to the median ignores missed and doubled beats.
    """
    gaps = gaps[gaps > MIN_BEAT_GAP]
    if len(gaps) == 0:
        return None
    # An actual gap, not the midpoint of two: that can be far from every gap.
    median = np.percentile(gaps, 50, method="lower")
    return float(gaps[np.abs(gaps - median) <= 0.15 * median].mean())


def build_tempo(beats: np.ndarray) -> TempoMap:
    gaps = np.diff(beats)
    typical = _typical_gap(gaps)
    if typical is None:
        return TempoMap(bpm=None, points=[], varies=False)
    points = []
    for i in range(0, max(1, len(gaps) - TEMPO_WINDOW // 2), TEMPO_WINDOW // 2):
        if gap := _typical_gap(gaps[i : i + TEMPO_WINDOW]):
            points.append(TempoPoint(time=float(beats[i]), bpm=60 / gap))
    bpm = 60 / typical
    low, high = np.percentile([p.bpm for p in points], [10, 90])
    return TempoMap(bpm=bpm, points=points, varies=bool((high - low) / bpm > VARIES_ABOVE))
