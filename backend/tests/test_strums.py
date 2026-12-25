"""Strokes from scores, and where a strumming pattern may be shown."""

import numpy as np
import pytest

from guitar_ai.analysis.strums import find_strokes, read_strums
from guitar_ai.models.base import RawStrums
from guitar_ai.schemas import Measure

MEASURES = [Measure(number=i + 1, start=i * 2, end=i * 2 + 2, beats=4) for i in range(4)]


def scores(*strokes, seconds=8.0):
    """What the model reports for (time, down, up): triangles of 50 ms to each side."""
    frames = np.arange(round(seconds * 100)) / 100
    out = np.zeros((len(frames), 3), dtype=np.float32)
    for time, *tops in strokes:
        shape = np.clip(1 - np.abs(frames - time) / 0.05, 0, 1)
        for kind, top in enumerate(tops):
            out[:, kind] = np.maximum(out[:, kind], top * shape)
    return RawStrums(out, 100)


def struck(*groups):
    return [time + 0.005 * i for time, notes in groups for i in range(notes)]


def test_strokes_are_found_between_frames_with_their_direction():
    strokes = find_strokes(scores((0.503, 0.8, 0.0), (1.0, 0.1, 0.7), (1.5, 0.2, 0.0)))
    assert [s.time for s in strokes] == pytest.approx([0.503, 1.0], abs=0.002)
    assert [s.direction for s in strokes] == ["down", "up"]
    assert strokes[0].score == pytest.approx(0.8, abs=0.06)


def test_a_direction_the_model_doubts_is_unknown():
    down, up = scores((1.0, 0.6, 0.0)), scores((1.02, 0.0, 0.5))
    both = RawStrums(down.scores + up.scores, 100)
    assert [s.direction for s in find_strokes(both)] == [None]
    # A muted stroke has no direction in this model.
    assert [s.direction for s in find_strokes(scores((1.0, 0.0, 0.0, 0.9)))] == [None]


EIGHTHS = [(i * 0.25, i % 2) for i in range(8)]


def pattern(bar):
    return [(2 * bar + t, 0.0 if up else 0.7, 0.7 if up else 0.0) for t, up in EIGHTHS]


def test_only_strummed_bars_show_strokes():
    # The model reports the same strokes in bars 2 and 3, but in bar 3 single notes are picked.
    strokes = find_strokes(scores(*pattern(1), *pattern(2)))
    onsets = struck(
        *[(2 + t, 3 if up else 5) for t, up in EIGHTHS], *[(4 + t, 1) for t, _ in EIGHTHS]
    )
    reading = read_strums(strokes, onsets, MEASURES)
    assert [(p.first_bar, p.last_bar) for p in reading.passages] == [(2, 2)]
    assert [s.direction for s in reading.strokes] == ["down", "up"] * 4
    assert (reading.strummed_bars, reading.bars) == (1, 2)


def test_a_few_plucked_chords_are_not_a_strumming_pattern():
    chords = [(0.0, 0.7), (1.0, 0.7), (2.0, 0.7), (3.0, 0.7)]
    reading = read_strums(
        find_strokes(scores(*chords)), struck(*[(t, 5) for t, _ in chords]), MEASURES
    )
    assert (reading.strokes, reading.passages, reading.strummed_bars) == ([], [], 0)


def test_nothing_at_all():
    reading = read_strums(find_strokes(scores()), [], MEASURES)
    assert (reading.strokes, reading.bars) == ([], 0)
