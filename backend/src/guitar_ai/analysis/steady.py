"""A steadier reading of detected beats and downbeats.

This is a view, like the chord levels: the stored prediction is never changed.
It drops beats that come impossibly soon after another, keeps counting through
silences in a steady passage, and picks the most plausible sequence of bars for
the whole song instead of trusting each downbeat alone. A real change of meter
survives because it is supported by several bars; one odd bar rarely is.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

import numpy as np

FRAMES_PER_SECOND = 50  # of the downbeat logits
TOO_SOON = 0.6  # of the usual gap nearby
SHORTEST_BEAT = 0.2  # seconds; nobody counts faster than 300 BPM
STEADY = 0.15  # how far neighbouring gaps may be from the usual one
LONGEST_SILENCE = 12  # beats; after more, nobody can tell where the pulse went
STEADY_SILENCE = 0.1  # how much the pulse may drift in a silence
MOST_STRAY = 3  # isolated beats around a silence that may be ignored
PAUSE = 2.5  # usual gaps; after a longer silence the bars start afresh

# In units of downbeat evidence (log-odds), limited so no single beat decides.
STRONGEST, WEAKEST = 4.0, -2.0
ODD_BAR = 6.0  # one bar that differs from its neighbours
NEW_METER = 8.0  # a change that lasts
# Per bar and beat of difference from the song's usual meter. Without it, longer bars would
# win wherever the evidence is weak, simply because they need fewer bar lines.
UNUSUAL = 0.7
LONGEST_BAR = 7


@dataclass
class SteadyBeats:
    beats: np.ndarray
    downbeats: np.ndarray
    confidence: np.ndarray | None  # NaN where a beat was counted, not heard


def steady_beats(
    beats: np.ndarray,
    downbeats: np.ndarray,
    confidence: np.ndarray | None = None,
    downbeat_logits: np.ndarray | None = None,
) -> SteadyBeats:
    if len(beats) < 4:
        return SteadyBeats(beats, downbeats, confidence)
    evidence = _evidence(beats, downbeats, downbeat_logits)
    trust = np.ones(len(beats)) if confidence is None else np.asarray(confidence, dtype=float)
    times, evidence, trust = _drop_doubles(np.asarray(beats, dtype=float), evidence, trust)
    times, evidence, trust = _fill_missed(times, evidence, trust)
    starts = _bar_starts(times, evidence, _main_meter(beats, downbeats)) if len(downbeats) else []
    return SteadyBeats(times, times[starts], None if confidence is None else trust)


def _evidence(beats, downbeats, logits) -> np.ndarray:
    if logits is None:
        is_down = np.zeros(len(beats), dtype=bool)
        for time in downbeats:
            is_down[np.abs(beats - time).argmin()] = True
        return np.where(is_down, 3.0, WEAKEST)
    frames = np.clip(np.round(beats * FRAMES_PER_SECOND).astype(int), 0, len(logits) - 1)
    return np.clip(logits[frames], WEAKEST, STRONGEST).astype(float)


def _main_meter(beats: np.ndarray, downbeats: np.ndarray) -> int | None:
    lengths = np.diff(np.searchsorted(beats, downbeats - 0.01))
    counts = Counter(int(n) for n in lengths if 2 <= n <= LONGEST_BAR)
    return counts.most_common(1)[0][0] if counts else None


def _usual_gap(gaps: np.ndarray, i: int) -> float:
    return float(np.median(gaps[max(0, i - 8) : i + 9]))


def _drop_doubles(times, evidence, trust):
    """Where two beats are too close, keep the one that leaves the pulse most even."""
    times, evidence, trust = list(times), list(evidence), list(trust)
    i = 0
    while i < len(times) - 1:
        gaps = np.diff(times[max(0, i - 9) : i + 11])
        usual = float(np.median(gaps))
        if times[i + 1] - times[i] >= max(TOO_SOON * usual, SHORTEST_BEAT):
            i += 1
            continue

        def unevenness(kept: int, i=i, usual=usual) -> float:
            around = [times[k] for k in (i - 1, kept, i + 2) if 0 <= k < len(times)]
            uneven = sum(abs(np.log(max(g, 1e-3) / usual)) for g in np.diff(around))
            return uneven - 0.5 * trust[kept]

        keep, drop = (i, i + 1) if unevenness(i) <= unevenness(i + 1) else (i + 1, i)
        evidence[keep] = max(evidence[keep], evidence[drop])
        for values in (times, evidence, trust):
            del values[drop]
        i = max(i - 1, 0)
    return np.array(times), np.array(evidence), np.array(trust)


def _fill_missed(times, evidence, trust):
    """Keep counting through a gap when the pulse is steady on both sides of it.

    Stray beats next to the gap are part of the problem, so counting starts and ends
    where the pulse is steady. Bar lines heard in between are kept as anchors.
    """
    result, i = [], 0  # (time, evidence, trust)
    heard = list(zip(times, evidence, trust, strict=True))
    gaps = np.diff(times)
    while i < len(heard):
        filled = _count_through(times, evidence, gaps, i) if i < len(gaps) else None
        if filled is None:
            result.append(heard[i])
            i += 1
            continue
        end, counted = filled
        for time in counted:
            near = int(np.abs(times - time).argmin())
            result.append(heard[near] if times[near] == time else (time, 0.0, np.nan))
        i = end
    return tuple(np.array(column, dtype=float) for column in zip(*result, strict=True))


def _count_through(times, evidence, gaps, start: int) -> tuple[int, list[float]] | None:
    """If beats are missing soon after ``start``: where the pulse resumes, and all beats until then.

    The beat at ``start`` is included and the one where the pulse resumes is not.
    """
    usual = _usual_gap(gaps, start)
    regular = np.abs(gaps / usual - 1) <= STEADY
    end = start
    while end < len(gaps) and not regular[end]:
        end += 1
    if not 0 < end - start <= MOST_STRAY + 1 or gaps[start:end].max() < 1.5 * usual:
        return None
    if min(regular[max(0, start - 4) : start].sum(), regular[end : end + 4].sum()) < 3:
        return None
    if not regular[start - 1]:
        return None

    anchors = [start, *(k for k in range(start + 1, end) if evidence[k] > 0), end]
    beats: list[float] = []
    for a, b in zip(anchors, anchors[1:], strict=False):
        length = times[b] - times[a]
        count = round(length / usual)
        if not 1 <= count <= LONGEST_SILENCE:
            return None
        if abs(length / (count * usual) - 1) > (STEADY if count <= 2 else STEADY_SILENCE):
            return None
        pulse = np.linspace(times[a], times[b], count + 1)[:-1]
        for time in pulse:
            k = a + int(np.abs(times[a:b] - time).argmin())
            beats.append(float(times[k] if abs(times[k] - time) <= STEADY * usual else time))
    return end, beats


def _bar_starts(times: np.ndarray, evidence: np.ndarray, main: int | None) -> list[int]:
    gaps = np.diff(times)
    pauses = [i + 1 for i in range(len(gaps)) if gaps[i] > PAUSE * _usual_gap(gaps, i)]
    # Two bars of 2 and one of 4 sound alike, so half bars never become a new meter.
    meters = [
        m for m in range(2, LONGEST_BAR + 1) if m == main or not main or m >= main or main % m
    ]
    starts = []
    for a, b in zip([0, *pauses], [*pauses, len(times)], strict=True):
        found = [a + s for s in _best_bars(evidence[a:b], meters, main)]
        # After a pause, beats before the first bar line are not part of the bar before it.
        starts += [a, *found] if a and found and found[0] > a else found
    return starts


def _best_bars(evidence: np.ndarray, meters: list[int], main: int | None) -> list[int]:
    """The bar lines with the most evidence for the fewest irregularities.

    Dynamic programming: ``best[i, m]`` is the score of the best reading in which
    a bar starts at beat ``i`` and bars have ``m`` beats around there.
    """
    n = len(evidence)
    best = np.full((n, len(meters)), -np.inf)
    came_from: dict[tuple[int, int], tuple[int, int] | None] = {}
    for i in range(n):
        for k, meter in enumerate(meters):
            options = [(0.0, None)] if i < LONGEST_BAR else []  # the first bar, after a pickup
            for length in range(2, min(LONGEST_BAR, i) + 1):
                j = i - length
                if length == meter:
                    options.append((best[j, k], (j, k)))
                    other = int(best[j].argmax())
                    options.append((best[j, other] - NEW_METER, (j, other)))
                else:
                    options.append((best[j, k] - ODD_BAR, (j, k)))
            score, came_from[i, k] = max(options, key=lambda option: option[0])
            best[i, k] = score + evidence[i] - UNUSUAL * abs(meter - (main or meter))

    # The last bar may be cut short, but not run longer than its meter.
    ends = [(best[i, k], (i, k)) for k, m in enumerate(meters) for i in range(max(0, n - m), n)]
    node = max(ends)[1] if ends else None
    starts = []
    while node is not None:
        starts.append(node[0])
        node = came_from[node]
    return starts[::-1]
