"""From raw chord scores to chord events.

Every level is a *view*: a pure function of the stored raw scores. Nothing is
written back, so the model's exact output is always kept, and changing level
never runs the network.

* standard: what the model heard, without chords too short to be real;
* simple: for playing along. Changes fall on beats and every chord lasts;
* beginner: like simple, but slower, with plain major and minor chords only.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from ..models.base import RawChords
from ..schemas import ChordEvent, ChordLevel

# Kernel (frames of about 93 ms) and minimum duration recommended by ChordMini.
STANDARD_KERNEL = 9
STANDARD_MIN_DURATION = 0.5


@dataclass(frozen=True)
class PlayAlong:
    min_duration: float  # seconds; rounded up to 2, 4 or 8 beats
    triads_only: bool


PLAY_ALONG: dict[ChordLevel, PlayAlong] = {
    "simple": PlayAlong(min_duration=1.0, triads_only=False),
    "beginner": PlayAlong(min_duration=2.0, triads_only=True),
}
# How much better a new chord must fit, in log-probability summed over its beats.
CHANGE_COST = 2.0
# Chords mostly change on the 1 of a bar. A change one beat later is usually the same change
# heard late, so it needs clearer evidence; elsewhere in the bar nothing is different.
ON_THE_ONE = 1.0
JUST_AFTER = 3.0
PULSE_WITHOUT_BEATS = 0.5  # seconds

# The plain chord a beginner can play instead. Diminished chords have no exact
# equivalent; minor shares their root and third.
MINOR_LIKE = {"min", "min6", "min7", "minmaj7", "dim", "dim7", "hdim7"}


def build_chords(
    raw: RawChords,
    level: ChordLevel,
    beats: np.ndarray | None = None,
    downbeats: np.ndarray | None = None,
) -> list[ChordEvent]:
    """Beats and downbeats are only used by the play-along levels."""
    if len(raw.scores) == 0:
        return []
    if level in PLAY_ALONG:
        return _build_play_along(raw, PLAY_ALONG[level], beats, downbeats)
    scores = _smooth(raw.scores, STANDARD_KERNEL)
    classes = _absorb_short(scores.argmax(axis=1), raw.boundaries, STANDARD_MIN_DURATION)
    return _to_events(classes, scores, raw)


def count_raw(raw: RawChords) -> int:
    """Number of chords in the untouched prediction."""
    classes = raw.scores.argmax(axis=1)
    return int(np.count_nonzero(np.diff(classes))) + 1 if len(classes) else 0


def _build_play_along(
    raw: RawChords,
    settings: PlayAlong,
    beats: np.ndarray | None,
    downbeats: np.ndarray | None,
) -> list[ChordEvent]:
    duration = float(raw.boundaries[-1])
    if beats is None or len(beats) < 2:
        beats = np.arange(0, duration, PULSE_WITHOUT_BEATS)
    step = float(np.median(np.diff(beats))) if len(beats) > 1 else duration
    edges = _beat_edges(beats, step, duration)
    per_beat = _playable(_average_per_beat(raw, edges), settings.triads_only)

    span = 2
    while span * step < settings.min_duration and span < 8:
        span *= 2
    # Beats are never perfectly even, so allow the shortest chord a little less.
    costs = _change_costs(edges, downbeats)
    classes = _best_sequence(per_beat.scores, edges, step, 0.85 * span * step, costs)
    return _to_events(classes, per_beat.scores, per_beat)


def _beat_edges(beats: np.ndarray, step: float, duration: float) -> np.ndarray:
    """Beat times from 0 to the end, continuing the pulse where none was detected."""
    marks = [0.0, *beats[(beats > 0) & (beats < duration)], duration]
    edges = [0.0]
    for a, b in zip(marks, marks[1:], strict=False):
        parts = max(round((b - a) / step), 1) if step > 0 else 1
        edges += [a + (b - a) * k / parts for k in range(1, parts + 1)]
    return np.unique(edges)


def _change_costs(edges: np.ndarray, downbeats: np.ndarray | None) -> np.ndarray:
    """What starting a chord costs at each beat."""
    costs = np.full(len(edges), CHANGE_COST)
    if downbeats is not None and len(downbeats):
        ones = np.abs(edges[:, None] - downbeats).argmin(axis=0)
        costs[np.minimum(ones + 1, len(edges) - 1)] = JUST_AFTER
        costs[ones] = ON_THE_ONE
    return costs


def _average_per_beat(raw: RawChords, edges: np.ndarray) -> RawChords:
    """Mean scores inside each beat, counting frames cut by a beat in part."""
    totals = np.vstack([np.zeros(raw.scores.shape[1]), raw.scores]).astype(np.float64)
    totals[1:] *= np.diff(raw.boundaries)[:, None]
    totals = np.cumsum(totals, axis=0)
    position = np.interp(edges, raw.boundaries, np.arange(len(raw.boundaries)))
    whole = np.minimum(position.astype(int), len(totals) - 2)
    at_edges = totals[whole] + (position - whole)[:, None] * (totals[whole + 1] - totals[whole])
    return RawChords(np.diff(at_edges, axis=0) / np.diff(edges)[:, None], raw.labels, edges)


def _playable(raw: RawChords, triads_only: bool) -> RawChords:
    """Log-probabilities of chords a person can play, so "unknown" is left out.

    For beginners the probabilities of a whole family are added up: C, Cmaj7 and
    Csus4 all count as evidence for C, which beats relabelling the winner alone.
    """
    target = []
    for label in raw.labels:
        root, quality = parse_label(label)
        if triads_only and root:
            label = f"{root}:{'min' if quality in MINOR_LIKE else 'maj'}"
        target.append(label)
    labels = [name for name in dict.fromkeys(target) if name != "X"]
    probability = _softmax(raw.scores)
    grouped = np.stack(
        [probability[:, [t == name for t in target]].sum(axis=1) for name in labels], axis=1
    )
    return replace(raw, scores=np.log(grouped + 1e-9), labels=labels)


def _best_sequence(
    scores: np.ndarray, edges: np.ndarray, step: float, minimum: float, costs: np.ndarray
) -> np.ndarray:
    """The most likely chord sequence in which every chord lasts at least ``minimum``.

    Dynamic programming over the whole song. ``best[i]`` is the score of the best
    sequence ending at edge ``i``; ``opened[c]`` is the best place to have started
    chord ``c`` among the edges already far enough in the past.
    """
    beats, chords = scores.shape
    evidence = np.vstack([np.zeros(chords), np.cumsum(scores * np.diff(edges)[:, None], axis=0)])
    evidence /= step
    best = np.full(beats + 1, -np.inf)
    best[0] = 0.0
    chosen = np.zeros((beats + 1, 2), dtype=int)  # start edge and chord of the last segment
    opened, opened_at = np.full(chords, -np.inf), np.zeros(chords, dtype=int)
    candidate = 0
    for i in range(1, beats + 1):
        while candidate < i and edges[i] - edges[candidate] >= minimum:
            value = best[candidate] - evidence[candidate] - costs[candidate]
            better = value > opened
            opened[better], opened_at[better] = value[better], candidate
            candidate += 1
        chord = int(np.argmax(opened + evidence[i]))
        best[i] = opened[chord] + evidence[i, chord]
        chosen[i] = opened_at[chord], chord

    if not np.isfinite(best[-1]):  # shorter than a single minimum-length chord
        return np.full(beats, int(evidence[-1].argmax()))
    classes, end = np.empty(beats, dtype=int), beats
    while end > 0:
        start, chord = chosen[end]
        classes[start:end] = chord
        end = start
    return classes


def _to_events(classes: np.ndarray, scores: np.ndarray, raw: RawChords) -> list[ChordEvent]:
    probability = _softmax(scores)
    edges = np.flatnonzero(np.diff(classes)) + 1
    events = []
    for a, b in zip([0, *edges], [*edges, len(classes)], strict=True):
        index = int(classes[a])
        root, quality = parse_label(raw.labels[index])
        events.append(
            ChordEvent(
                start=float(raw.boundaries[a]),
                end=float(raw.boundaries[b]),
                label=raw.labels[index],
                root=root,
                quality=quality,
                confidence=float(probability[a:b, index].mean()),
            )
        )
    return events


def parse_label(label: str) -> tuple[str | None, str | None]:
    """ "A:min7" -> ("A", "min7"). "N" (no chord) and "X" (unknown) have neither."""
    root, _, quality = label.partition(":")
    return (root, quality) if quality else (None, None)


def _softmax(scores: np.ndarray) -> np.ndarray:
    shifted = np.exp(scores - scores.max(axis=1, keepdims=True))
    return shifted / shifted.sum(axis=1, keepdims=True)


def _smooth(scores: np.ndarray, kernel: int) -> np.ndarray:
    """Gaussian over time, matching the shape used by the ChordMini authors."""
    offsets = np.arange(kernel) - kernel // 2
    weights = np.exp(-0.5 * (offsets / (kernel / 6)) ** 2)
    weights /= weights.sum()
    padded = np.pad(scores, ((kernel // 2, kernel // 2), (0, 0)), mode="edge")
    windows = np.lib.stride_tricks.sliding_window_view(padded, kernel, axis=0)
    return windows @ weights


def _absorb_short(classes: np.ndarray, boundaries: np.ndarray, minimum: float) -> np.ndarray:
    """Merge the shortest too-short chord into its longer neighbour, repeatedly.

    ChordMini's own script deletes short chords instead, leaving gaps in the song.
    """
    edges = np.flatnonzero(np.diff(classes)) + 1
    segments = [
        [int(a), int(b), int(classes[a])]
        for a, b in zip([0, *edges], [*edges, len(classes)], strict=True)
    ]

    def length(segment: list[int]) -> float:
        return float(boundaries[segment[1]] - boundaries[segment[0]])

    while len(segments) > 1:
        i = min(range(len(segments)), key=lambda k: length(segments[k]))
        if length(segments[i]) >= minimum:
            break
        neighbours = [k for k in (i - 1, i + 1) if 0 <= k < len(segments)]
        j = max(neighbours, key=lambda k: length(segments[k]))
        low, high = min(i, j), max(i, j)
        segments[low : high + 1] = [[segments[low][0], segments[high][1], segments[j][2]]]
        # Absorbing a chord can bring two equal neighbours together.
        for k in (low, low - 1):
            if 0 <= k < len(segments) - 1 and segments[k][2] == segments[k + 1][2]:
                segments[k : k + 2] = [[segments[k][0], segments[k + 1][1], segments[k][2]]]

    result = np.empty_like(classes)
    for a, b, index in segments:
        result[a:b] = index
    return result
