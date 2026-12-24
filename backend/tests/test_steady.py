"""The steady reading must repair errors without flattening real music."""

import numpy as np
import pytest

from guitar_ai.analysis.measures import build_beats, build_measures
from guitar_ai.analysis.steady import steady_beats


def song(*bars, gap=0.5):
    """Beats and downbeats for bars with these numbers of beats."""
    beats = np.arange(sum(bars)) * gap + 1
    return beats, beats[np.cumsum([0, *bars[:-1]])]


def bars_of(result):
    return [m.beats for m in build_measures(build_beats(result.beats, result.downbeats, None), 1e9)]


@pytest.mark.parametrize("meter", [2, 3, 4, 5, 6, 7])
def test_a_regular_song_is_left_alone(meter):
    beats, downbeats = song(*[meter] * 12)
    result = steady_beats(beats, downbeats)
    assert np.array_equal(result.beats, beats)
    assert np.array_equal(result.downbeats, downbeats)


def test_a_double_beat_disappears_and_the_even_one_stays():
    beats, downbeats = song(*[4] * 10)
    doubled = np.sort([*beats, beats[16] - 0.08])
    result = steady_beats(doubled, np.sort([*downbeats, beats[16] - 0.08]))
    assert np.array_equal(result.beats, beats)
    assert bars_of(result) == [4] * 10


def test_a_real_change_of_meter_survives():
    result = steady_beats(*song(*[4] * 8, *[3] * 8, *[4] * 8))
    assert bars_of(result) == [4] * 8 + [3] * 8 + [4] * 8


def test_half_bars_are_joined():
    assert bars_of(steady_beats(*song(*[4] * 8, *[2] * 8, *[4] * 8))) == [4] * 20


def test_one_false_or_missing_downbeat_changes_nothing():
    beats, downbeats = song(*[4] * 12)
    assert np.array_equal(steady_beats(beats, np.delete(downbeats, 5)).downbeats, downbeats)
    extra = np.sort([*downbeats, beats[21]])
    assert np.array_equal(steady_beats(beats, extra).downbeats, downbeats)


def test_one_genuinely_long_bar_moves_the_following_bars():
    assert bars_of(steady_beats(*song(4, 4, 4, 4, 6, 4, 4, 4, 4))) == [4] * 4 + [6] + [4] * 4


def test_only_a_beat_missed_in_a_steady_passage_is_filled():
    beats, downbeats = song(*[4] * 10)
    result = steady_beats(np.delete(beats, 18), downbeats, np.ones(39))
    assert np.allclose(result.beats, beats)
    assert np.flatnonzero(np.isnan(result.confidence)).tolist() == [18]

    later = np.where(np.arange(40) >= 20, beats + 8, beats)  # too long to keep counting
    assert len(steady_beats(later, later[::4]).beats) == 40


def test_speeding_up_is_kept():
    beats = np.cumsum(np.linspace(0.9, 0.4, 60))
    assert np.array_equal(steady_beats(beats, beats[::4]).beats, beats)


def test_no_downbeats_means_no_invented_bars():
    beats, _ = song(4, 4, 4)
    assert len(steady_beats(beats, np.array([])).downbeats) == 0


def test_weak_evidence_does_not_invent_long_bars():
    beats, downbeats = song(*[4] * 20)
    logits = np.full(4000, -6.0)  # the first 40 beats give no hint at all
    logits[np.round(downbeats[10:] * 50).astype(int)] = 6
    assert set(bars_of(steady_beats(beats, downbeats[10:], None, logits))[1:]) == {4}


def test_a_silence_is_counted_when_the_pulse_goes_on():
    beats, downbeats = song(*[4] * 12)
    heard = np.delete(beats, slice(18, 24))  # the last half of a bar and a whole one
    result = steady_beats(heard, np.delete(downbeats, 5), np.ones(len(heard)))
    assert np.allclose(result.beats, beats)
    assert bars_of(result) == [4] * 12
    assert np.isnan(result.confidence).sum() == 6


def test_a_silence_is_not_counted_in_free_time():
    free = np.cumsum([1, 0.7, 1.2, 0.8, 1.3, 0.6, 4.0, 1.3, 0.7, 1.1, 0.6, 1.2])
    result = steady_beats(free, free[[0, 6]], np.ones(len(free)))
    assert not np.isnan(result.confidence).any()


def test_a_stray_beat_inside_a_silence_does_not_stop_the_count():
    beats, downbeats = song(*[4] * 12)
    heard = np.sort([*np.delete(beats, slice(17, 24)), beats[17] + 0.33])
    result = steady_beats(heard, np.delete(downbeats, 5), np.ones(len(heard)))
    assert np.allclose(result.beats, beats)
    assert bars_of(result) == [4] * 12
