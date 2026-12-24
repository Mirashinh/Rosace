"""From raw chord scores to chord events.

Smoothing is a *view*: a pure function of the stored raw scores. Nothing it does
is written back, so "off" always returns the model's exact output, including
chords shorter than half a second, and changing level never runs the network.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..models.base import RawChords
from ..schemas import ChordEvent, SmoothingLevel


@dataclass(frozen=True)
class Smoothing:
    kernel: int  # frames (about 93 ms each) in the Gaussian applied to the scores
    min_duration: float  # seconds; shorter chords merge into a neighbour


# "standard" uses the kernel and minimum duration recommended by ChordMini.
LEVELS: dict[SmoothingLevel, Smoothing | None] = {
    "off": None,
    "light": Smoothing(kernel=5, min_duration=0.25),
    "standard": Smoothing(kernel=9, min_duration=0.5),
}


def build_chords(raw: RawChords, level: SmoothingLevel) -> list[ChordEvent]:
    if len(raw.scores) == 0:
        return []
    settings = LEVELS[level]
    scores = raw.scores if settings is None else _smooth(raw.scores, settings.kernel)
    classes = scores.argmax(axis=1)
    if settings is not None:
        classes = _absorb_short(classes, raw.boundaries, settings.min_duration)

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
