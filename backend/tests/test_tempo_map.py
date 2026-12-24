"""The metronome's pulse must be even, yet follow what really changes."""

import numpy as np
import pytest

from guitar_ai.analysis.tempo_map import even_pulse


def on_grid(times):
    """What the model reports: times rounded to its 20 ms frames."""
    return np.round(np.asarray(times) * 50) / 50


def test_model_rounding_becomes_an_even_pulse():
    true = 1 + np.arange(64) * 0.293
    pulse, sections = even_pulse(on_grid(true), on_grid(true)[::4])
    assert np.ptp(np.diff(pulse)) < 1e-6
    assert np.abs(pulse - true).max() < 0.01
    assert len(sections) == 1 and sections[0].start_bpm == pytest.approx(60 / 0.293, abs=0.3)


def test_a_slow_start_is_its_own_section():
    true = np.concatenate([np.arange(16) * 1.0, 16 + np.arange(48) * 0.65])
    pulse, sections = even_pulse(on_grid(true), on_grid(true)[::4])
    assert [round(s.start_bpm) for s in sections] == [60, 92]
    assert sections[0].end == sections[1].start == pytest.approx(16, abs=0.02)
    assert np.abs(pulse - true).max() < 0.02


def test_a_gradual_change_is_one_smooth_section():
    true = np.concatenate([[0], np.cumsum(np.linspace(0.75, 0.6, 64))])
    pulse, sections = even_pulse(on_grid(true), on_grid(true)[::4])
    assert len(sections) == 1
    assert sections[0].start_bpm < 82 and sections[0].end_bpm > 98
    assert np.abs(np.diff(pulse, 2)).max() < 0.005


def test_one_late_beat_does_not_move_the_click():
    true = np.arange(64) * 0.5
    late = true.copy()
    late[30] += 0.12
    pulse, sections = even_pulse(late, true[::4])
    assert len(sections) == 1 and np.abs(pulse - true).max() < 0.02


def test_the_pulse_stops_in_a_long_pause_but_not_for_one_missing_beat():
    beats = np.concatenate([np.arange(24) * 0.5, 30 + np.arange(24) * 0.5])
    pulse, sections = even_pulse(np.delete(beats, 10), beats[::4])
    assert np.allclose(pulse, beats, atol=0.01)
    assert len(sections) == 2


@pytest.mark.parametrize("beats", [[], [1.0], [1.0, 1.5], [1.0, 1.5, 2.1, 2.6]])
def test_very_few_beats(beats):
    assert np.array_equal(even_pulse(np.array(beats), np.array([]))[0], beats)
