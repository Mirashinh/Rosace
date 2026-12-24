"""Interpretation of raw predictions: no neural networks involved."""

import numpy as np
import pytest

from guitar_ai.analysis.chords import build_chords
from guitar_ai.analysis.measures import build_beats, build_measures, build_tempo, estimate_meter
from guitar_ai.models.base import RawChords

LABELS = ["C:maj", "A:min", "G:7", "N"]


def beats_every(gap, count, start=0.0):
    return start + np.arange(count) * gap


def test_waltz_stays_in_three():
    times = beats_every(0.5, 24)
    measures = build_measures(build_beats(times, times[::3], None), 12)
    assert {m.beats for m in measures} == {3}
    assert estimate_meter(measures) == (3, 1.0)


def test_pickup_and_changing_meter_are_preserved():
    times = beats_every(0.5, 16, start=1.0)
    downbeats = times[[2, 6, 10, 13]]  # two pickup beats, then 4, 4, 3 and a last bar of 3
    beats = build_beats(times, downbeats, None)
    measures = build_measures(beats, 20)
    assert [(m.number, m.beats) for m in measures] == [(0, 2), (1, 4), (2, 4), (3, 3), (4, 3)]
    assert [b.position for b in beats[:4]] == [None, None, 1, 2]
    assert all(a.end == b.start for a, b in zip(measures, measures[1:], strict=False))
    assert beats[0].confidence is None


def test_no_downbeats_means_no_invented_measures():
    beats = build_beats(beats_every(0.5, 8), np.array([]), None)
    assert build_measures(beats, 4) == []
    assert estimate_meter([]) == (None, None)


def test_tempo_is_robust_and_reports_change():
    steady = np.delete(beats_every(0.5, 60), 30)  # one missed beat
    tempo = build_tempo(steady)
    assert tempo.bpm == pytest.approx(120) and not tempo.varies

    speeding_up = np.cumsum(np.linspace(0.75, 0.5, 80))
    tempo = build_tempo(speeding_up)
    assert tempo.varies
    assert tempo.points[0].bpm < 85 and tempo.points[-1].bpm > 112


def test_tempo_is_not_rounded_by_the_model_frame_grid():
    on_grid = np.round(beats_every(60 / 96, 100) * 50) / 50
    assert build_tempo(on_grid).bpm == pytest.approx(96, abs=0.1)
    assert not build_tempo(on_grid).varies


@pytest.mark.parametrize("beats", [[], [1.0], [1.0, 1.0]])
def test_too_few_beats_give_no_tempo(beats):
    assert build_tempo(np.array(beats)).bpm is None


def raw_from(classes, frame=0.1):
    scores = np.eye(len(LABELS), dtype=np.float32)[classes] * 5
    return RawChords(scores, LABELS, np.arange(len(classes) + 1) * frame)


def test_raw_view_keeps_even_the_shortest_chord():
    classes = np.repeat([0, 1, 0, 2, 3], [20, 1, 20, 3, 20])
    raw = raw_from(classes)
    before = raw.scores.copy()

    exact = build_chords(raw, "off")
    assert [c.label for c in exact] == ["C:maj", "A:min", "C:maj", "G:7", "N"]
    assert exact[1].end - exact[1].start == pytest.approx(0.1)

    smoothed = build_chords(raw, "standard")
    assert [c.label for c in smoothed] == ["C:maj", "N"]
    # Smoothing is a view: the prediction is untouched and "off" is still exact.
    assert np.array_equal(raw.scores, before)
    assert build_chords(raw, "off") == exact


@pytest.mark.parametrize("level", ["off", "light", "standard"])
def test_chords_always_cover_the_song_without_gaps(level):
    classes = np.random.default_rng(0).integers(0, 4, 300)
    chords = build_chords(raw_from(classes), level)
    assert chords[0].start == 0 and chords[-1].end == pytest.approx(30)
    assert all(a.end == b.start for a, b in zip(chords, chords[1:], strict=False))
    assert all(a.label != b.label for a, b in zip(chords, chords[1:], strict=False))
    if level == "standard":
        assert min(c.end - c.start for c in chords) >= 0.5 - 1e-9


def test_no_chord_has_no_root():
    chord = build_chords(raw_from(np.array([3])), "off")[0]
    assert (chord.label, chord.root, chord.quality) == ("N", None, None)
    assert 0 < chord.confidence <= 1
