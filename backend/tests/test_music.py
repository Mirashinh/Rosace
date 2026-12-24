"""Interpretation of raw predictions: no neural networks involved."""

import numpy as np
import pytest

from guitar_ai.analysis.chords import build_chords, count_raw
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


def test_levels_are_views_and_leave_the_prediction_untouched():
    raw = raw_from(np.repeat([0, 1, 0, 2, 3], [20, 1, 20, 3, 20]))
    before = raw.scores.copy()
    assert [c.label for c in build_chords(raw, "standard")] == ["C:maj", "N"]
    build_chords(raw, "simple"), build_chords(raw, "beginner")
    assert np.array_equal(raw.scores, before)
    assert count_raw(raw) == 5


@pytest.mark.parametrize("level", ["standard", "simple", "beginner"])
def test_chords_always_cover_the_song_without_gaps(level):
    classes = np.random.default_rng(0).integers(0, 4, 300)
    chords = build_chords(raw_from(classes), level, beats_every(0.6, 40, start=3.0))
    assert chords[0].start == 0 and chords[-1].end == pytest.approx(30)
    assert all(a.end == b.start for a, b in zip(chords, chords[1:], strict=False))
    assert all(a.label != b.label for a, b in zip(chords, chords[1:], strict=False))
    if level == "standard":
        assert min(c.end - c.start for c in chords) >= 0.5 - 1e-9


def test_no_chord_has_no_root():
    chord = build_chords(raw_from(np.array([3])), "standard")[0]
    assert (chord.label, chord.root, chord.quality) == ("N", None, None)
    assert 0 < chord.confidence <= 1


@pytest.mark.parametrize("gap", [0.3, 0.5, 0.8])
@pytest.mark.parametrize(("level", "minimum"), [("simple", 1.0), ("beginner", 2.0)])
def test_play_along_changes_on_beats_and_chords_last(level, minimum, gap):
    beats = beats_every(gap, round(30 / gap))
    classes = np.random.default_rng(0).integers(0, 4, 300)
    chords = build_chords(raw_from(classes), level, beats)
    assert min(c.end - c.start for c in chords) >= 0.85 * minimum
    for chord in chords[1:]:
        assert np.abs(beats - chord.start).min() < 1e-6


def test_simple_moves_a_late_change_to_its_beat():
    raw = raw_from(np.repeat([0, 1], [23, 27]))  # changes at 2.3 s, beats every 0.6 s
    chords = build_chords(raw, "simple", beats_every(0.6, 8, start=0.6))
    assert [c.label for c in chords] == ["C:maj", "A:min"]
    assert chords[0].end == pytest.approx(2.4)


def test_beginner_has_only_major_and_minor():
    labels = ["C:sus4", "C:maj7", "A:min", "A:min7", "B:hdim7", "X", "N"]
    scores = np.eye(7, dtype=np.float32)[np.repeat(np.arange(7), 40)] * 9
    raw = RawChords(scores, labels, np.arange(281) * 0.1)
    names = [c.label for c in build_chords(raw, "beginner", beats_every(0.5, 56))]
    assert names[:3] == ["C:maj", "A:min", "B:min"] and names[-1] == "N"
    assert set(names) <= {"C:maj", "A:min", "B:min", "N"}


def test_beginner_adds_up_evidence_for_the_same_root():
    # G wins every frame alone, but C is heard as three different kinds of C.
    scores = np.log(np.array([[0.2, 0.2, 0.2, 0.4]] * 100))
    raw = RawChords(scores, ["C:maj", "C:sus4", "C:maj7", "G:maj"], np.arange(101) * 0.1)
    assert [c.label for c in build_chords(raw, "beginner")] == ["C:maj"]


def test_uneven_beats_never_break_the_tempo():
    # Half short and half long gaps: the median lies between them, close to neither.
    uneven = np.cumsum([0.0] + [0.3, 0.9] * 8)
    beats = np.concatenate([uneven, uneven[-1] + beats_every(0.6, 40, start=0.6)])
    tempo = build_tempo(beats)
    assert np.isfinite(tempo.bpm) and all(np.isfinite(p.bpm) for p in tempo.points)
    assert tempo.varies


def change_on_beat_two(doubt):
    """C to A minor one beat into the bar at 4 s; ``doubt`` is how close that first beat was."""
    raw = raw_from(np.repeat([0, 1], [45, 35]))
    raw.scores[40:45, 1] = raw.scores[0].max() - doubt
    beats = beats_every(0.5, 16)
    with_bars = build_chords(raw, "simple", beats, beats[::4])
    assert build_chords(raw, "simple", beats)[1].start == pytest.approx(4.5)  # without bars
    return with_bars[1].start


def test_play_along_prefers_a_change_on_the_one_when_in_doubt():
    assert change_on_beat_two(doubt=1.0) == pytest.approx(4.0)


def test_play_along_keeps_a_clear_change_on_beat_two():
    assert change_on_beat_two(doubt=6.0) == pytest.approx(4.5)


def test_standard_ignores_the_bars():
    raw = raw_from(np.repeat([0, 1], [45, 35]))
    beats = beats_every(0.5, 16)
    assert build_chords(raw, "standard", beats, beats[::4]) == build_chords(raw, "standard")
