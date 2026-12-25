"""Notes to tab: which notes, where in the bar, and where on the neck."""

import numpy as np
import pytest

from rosace.models.base import RawNotes, RawTab
from rosace.models.guitab.vendor.notes import FPS, OPEN_PITCH, STRINGS
from rosace.schemas import Measure
from rosace.tab import build_tab
from rosace.tab.hearing import combine
from rosace.tab.parts import TICKS, Neck

BEAT = 0.5
BEATS = np.arange(17) * BEAT
MEASURES = [Measure(number=i + 1, start=i * 2, end=i * 2 + 2, beats=4) for i in range(4)]


def heard(*notes, seconds=9.0, strength=0.9):
    """What Guitab would report for (time, string, fret, length)."""
    frames = round(seconds * FPS)
    frets = np.zeros((frames, 6, 21), dtype=np.float16)
    frets[:, :, 0] = 1
    onsets = np.zeros((frames, 6), dtype=np.float16)
    for time, string, fret, length in notes:
        a, b, column = round(time * FPS), round((time + length) * FPS), STRINGS.index(string)
        frets[a:b, column] = 0
        frets[a:b, column, fret + 1] = strength
        frets[a:b, column, 0] = 1 - strength
        onsets[a, column] = strength
    return RawTab(frets, onsets, FPS)


def second(*notes):
    pitch, onset, offset = np.array(notes, dtype=float).reshape(-1, 3).T
    return RawNotes(pitch.astype(int), onset, offset)


def tab(raw, other=None, measures=MEASURES, beats=BEATS):
    made = build_tab(raw, other, measures, beats)
    return made.bars, made.notes, made.sure, made.left_out


def columns(bar):
    """(ticks from the start of the bar, notes) for every struck column."""
    out, at = [], 0
    for column in bar.content:
        if column.notes and not column.notes[0].tied:
            out.append((at, [(n.string, n.fret) for n in column.notes]))
        at += ticks(column)
    return out, at


def ticks(column):
    size = 4 * TICKS / column.value * (1.5 if column.dots else 1)
    return round(size * 2 / 3) if column.triplet else round(size)


def test_notes_land_on_their_place_in_the_bar():
    # beat 1, the "and" of 2, the last sixteenth of 3; then the 1 of the next bar, struck early
    raw = heard((0, 5, 3, 0.4), (0.76, 4, 2, 0.2), (1.37, 3, 0, 0.1), (1.985, 2, 1, 0.5))
    bars, count, _, left_out = tab(raw)
    assert (count, left_out) == (4, 0)
    assert columns(bars[0])[0] == [(0, [(5, 3)]), (36, [(4, 2)]), (66, [(3, 0)])]
    assert columns(bars[1])[0] == [(0, [(2, 1)])]


def test_triplets_are_recognised():
    third = BEAT / 3
    raw = heard(*[(0.5 + i * third, 3, i, 0.12) for i in range(3)], (1.0, 3, 5, 0.4))
    bars, *_ = tab(raw)
    assert [at for at, _ in columns(bars[0])[0]] == [24, 32, 40, 48]
    struck = [c for c in bars[0].content if c.notes]
    assert [c.triplet for c in struck[:3]] == [True] * 3 and not struck[3].triplet


@pytest.mark.parametrize("beats_per_bar", [3, 4, 5, 7])
def test_every_bar_is_exactly_full(beats_per_bar):
    rng = np.random.default_rng(beats_per_bar)
    length = beats_per_bar * BEAT
    measures = [
        Measure(number=i, start=i * length, end=(i + 1) * length, beats=beats_per_bar)
        for i in range(6)
    ]
    beats = np.arange(6 * beats_per_bar + 1) * BEAT
    times = np.sort(rng.uniform(0, 6 * length - 0.1, 60))
    notes = [(t, int(rng.integers(1, 7)), int(rng.integers(0, 12)), 0.15) for t in times]
    bars, *_ = tab(heard(*notes, seconds=6 * length + 1), None, measures, beats)
    for bar in bars:
        assert sum(ticks(c) for c in bar.content) == beats_per_bar * TICKS
        starts = [c.start for c in bar.content]
        assert starts == sorted(starts) and starts[0] == pytest.approx(bar.start)


def test_the_grid_follows_the_player():
    beats = np.array([0, 0.5, 1.1, 1.8, 2.6])  # slowing down
    measures = [Measure(number=1, start=0, end=2.6, beats=4)]
    raw = heard((1.1, 3, 2, 0.2), (1.45, 3, 4, 0.2), (1.8, 3, 5, 0.4))
    bars, *_ = tab(raw, None, measures, beats)
    assert [at for at, _ in columns(bars[0])[0]] == [48, 60, 72]


def test_a_short_note_is_followed_by_a_rest():
    bars, *_ = tab(heard((0, 5, 3, 0.2), (1.5, 5, 3, 0.4)))
    first, *rest = bars[0].content
    assert first.notes and first.value == 8
    assert not rest[0].notes


def test_a_gap_of_half_a_beat_is_not_a_rest():
    bars, *_ = tab(heard((0, 5, 3, 0.2), (0.5, 5, 5, 0.2), (1.0, 5, 3, 1.0)))
    assert all(column.notes for column in bars[0].content)


def test_a_single_wobble_is_not_a_triplet():
    # Straight eighths for two bars, one of them played late enough to look like a triplet
    times = [i * BEAT / 2 for i in range(32)]
    times[5] += 0.08
    bars, *_ = tab(heard(*[(t, 5, 3 + i % 3, 0.2) for i, t in enumerate(times)]))
    assert not any(column.triplet for bar in bars for column in bar.content)


def test_two_models_agree_or_not():
    raw = heard((0, 5, 3, 0.4), (0.5, 4, 2, 0.4))  # C3 and E3
    faint = heard((1.0, 3, 0, 0.4), strength=0.3)  # too weak to be a note by itself
    raw.frets[round(FPS) :] = faint.frets[round(FPS) :]
    other = second((48, 0.0, 0.4), (55, 1.0, 1.4), (70, 1.5, 1.9))
    notes = {n.pitch: n.sure for n in combine(raw, other)}
    # both; only Guitab; only MuScriptor, twice
    assert notes == {48: True, 52: False, 55: False, 70: False}
    assert {n.sure for n in combine(raw, None)} == {None}


def test_one_note_heard_twice_is_written_once():
    raw = heard((0.0, 5, 3, 0.05), (0.07, 5, 3, 0.3))
    assert len(combine(raw, second((48, 0.0, 0.4)))) == 1
    assert len(combine(raw, None)) == 1


def test_a_slow_strum_stays_one_chord():
    # 0.7 s per beat; four strings within 75 ms
    beats = np.arange(5) * 0.7
    measures = [Measure(number=1, start=0, end=2.8, beats=4)]
    raw = heard(
        *[(0.7 + 0.025 * i, s, f, 0.5) for i, (s, f) in enumerate([(5, 3), (4, 2), (3, 0), (2, 1)])]
    )
    bars, *_ = tab(raw, None, measures, beats)
    assert [(at, len(notes)) for at, notes in columns(bars[0])[0]] == [(24, 4)]


def test_guitab_decides_between_equal_positions():
    # The same E4 on three strings
    for string, fret in ((1, 0), (2, 5), (3, 9)):
        bars, *_ = tab(heard((0, string, fret, 0.4)))
        assert columns(bars[0])[0] == [(0, [(string, fret)])]


def test_a_chord_can_be_held_by_a_hand():
    # A note that only MuScriptor hears has to fit in with an open C chord
    shape = [(5, 3), (4, 2), (3, 0), (2, 1)]
    raw = heard(*[(0, s, f, 0.4) for s, f in shape])
    raw.frets[:30, STRINGS.index(1), 1] = 0.25
    other = second(*[(OPEN_PITCH[s] + f, 0.0, 0.4) for s, f in [*shape, (1, 0)]])
    bars, count, sure, _ = tab(raw, other)
    assert columns(bars[0])[0][0][1] == [(1, 0), (2, 1), (3, 0), (4, 2), (5, 3)]
    assert (count, sure) == (5, 4)


def test_a_stretch_is_played_somewhere_else():
    # F2 with C4 at the 15th fret of the next string: no hand can, but C4 is also on the B string
    bars, count, *_ = tab(heard((0, 6, 1, 0.4), (0, 5, 15, 0.4)))
    assert count == 2
    assert columns(bars[0])[0] == [(0, [(2, 1), (6, 1)])]


def test_impossible_notes_are_left_out_and_counted():
    # E2 and F2 exist on the low string only
    raw = heard((0, 6, 1, 0.4), (20, 1, 0, 0.4), seconds=25)
    raw.frets[:30, STRINGS.index(6), 1] = 0.3
    bars, count, _, left_out = tab(raw, second((41, 0.0, 0.4), (40, 0.0, 0.4)))
    assert columns(bars[0])[0] == [(0, [(6, 1)])]  # the one both models hear
    assert (count, left_out) == (1, 2)  # the other, and a note after the last bar


def test_the_hand_stays_in_place():
    # D4 is equally likely on two strings; between notes at the 7th fret it is played there
    raw = heard((0, 4, 7, 0.4), (1.0, 4, 7, 0.4))
    span = slice(round(0.5 * FPS), round(0.9 * FPS))
    for string, fret in ((2, 3), (3, 7)):
        raw.frets[span, STRINGS.index(string), fret + 1] = 0.5
    bars, *_ = tab(raw, second((57, 0.0, 0.4), (62, 0.5, 0.9), (57, 1.0, 1.4)))
    placed = [notes for _, notes in columns(bars[0])[0]]
    assert placed == [[(4, 7)], [(3, 7)], [(4, 7)]]


def test_drop_d_is_recognised_by_its_low_notes():
    # Six low Ds; then E2, which Guitab sees as the open low string but is now the 2nd fret
    times = [0.5 * i for i in range(6)]
    raw = heard((3.0, 6, 0, 0.4))
    low = [(38, t, t + 0.4) for t in times]
    made = build_tab(raw, second(*low, (40, 3.0, 3.4)), MEASURES, BEATS)
    assert (made.neck.name, made.neck.tuned(6), made.neck.tuned(5)) == ("drop_d", 38, 45)
    struck = [notes for bar in made.bars for _, notes in columns(bar)[0]]
    assert struck == [[(6, 0)]] * 6 + [[(6, 2)]]
    # One stray low note is a mistake of the model, not a tuning.
    few = build_tab(raw, second(low[0], (40, 3.0, 3.4)), MEASURES, BEATS)
    assert few.neck.name == "standard" and few.notes == 1


def test_other_instruments_are_kept_out_of_a_leaky_guitar():
    raw = heard((0, 5, 3, 0.4), (0.5, 4, 2, 0.4), (1.0, 3, 0, 0.4))
    raw.frets[round(FPS) : round(1.4 * FPS), STRINGS.index(3), 1] = 0.3
    raw.onsets[round(FPS)] = 0
    other = second((48, 0.0, 0.4), (55, 1.0, 1.4))
    assert [n.pitch for n in combine(raw, other, clean=True)] == [48, 52, 55]
    assert [n.pitch for n in combine(raw, other, clean=False)] == [48]
    # With one model there is nothing to compare, so its notes stay.
    assert [n.pitch for n in combine(raw, None, clean=False)] == [48, 52]


def test_a_chord_shape_is_kept_while_it_is_picked():
    # A7, picked twice. Guitab leans towards the 5th fret of the low string for one A, but the
    # same A is an open string next to the fingers that hold the chord.
    pattern = [(0, 5, 0), (0.5, 4, 2), (1.0, 3, 0), (1.5, 2, 2)]
    raw = heard(*[(t + 2 * bar, s, f, 0.4) for bar in (0, 1) for t, s, f in pattern])
    span = slice(round(2.0 * FPS), round(2.4 * FPS))
    raw.frets[span, STRINGS.index(5), 1] = 0.3
    raw.frets[span, STRINGS.index(6), 6] = 0.6
    raw.onsets[round(2.0 * FPS), STRINGS.index(5)] = 0
    raw.onsets[round(2.0 * FPS), STRINGS.index(6)] = 0.9
    raw.frets[span, STRINGS.index(6), 0] = 0.4
    bars, *_ = tab(raw)
    first, second_time = (columns(bar)[0] for bar in bars[:2])
    assert first == second_time == [(24 * i, [(s, f)]) for i, (_, s, f) in enumerate(pattern)]


def test_the_first_chord_may_come_just_before_the_first_beat():
    measures = [Measure(number=1, start=1.0, end=3.0, beats=4)]
    raw = heard((0.97, 5, 3, 0.4), (0.96, 4, 2, 0.4), (0.3, 1, 0, 0.3))
    bars, count, _, left_out = tab(raw, None, measures, BEATS[2:7])
    assert columns(bars[0])[0] == [(0, [(4, 2), (5, 3)])]
    assert (count, left_out) == (2, 1)


E_SHAPE = {6: 0, 5: 2, 4: 2, 3: 1, 2: 0, 1: 0}


def sounding(neck_name, capo=0, shape=E_SHAPE):
    """What both models hear when somebody holds this shape: pitches, on standard strings."""
    neck = Neck(neck_name, capo)
    pitches = [neck.tuned(s) + capo + f for s, f in shape.items()]
    positions = {}  # Guitab hears a string that is too low for it as the next one, higher up
    for own, pitch in zip(shape, pitches, strict=True):
        if possible := [s for s in range(own, 7) if pitch >= OPEN_PITCH[s]]:
            positions[possible[0]] = pitch - OPEN_PITCH[possible[0]]
    raw = heard(*[(0, s, f, 0.4) for s, f in positions.items()])
    return raw, second(*[(p, 0.0, 0.4) for p in pitches])


@pytest.mark.parametrize("capo", [0, 2, 9])
@pytest.mark.parametrize("name", ["standard", "half_down", "whole_down"])
def test_a_shape_reads_the_same_in_every_lowered_tuning_and_with_a_capo(name, capo):
    raw, other = sounding(name, capo)
    made = build_tab(raw, other, MEASURES, BEATS, tuning=name, capo=capo)
    [(_, notes)] = columns(made.bars[0])[0]
    assert dict(notes) == E_SHAPE
    assert (made.neck.name, made.neck.capo, made.left_out) == (name, capo, 0)


@pytest.mark.parametrize(
    ("name", "open_strings"),
    [
        ("drop_d", [38, 45, 50, 55, 59, 64]),
        ("dadgad", [38, 45, 50, 55, 57, 62]),
        ("open_g", [38, 43, 50, 55, 59, 62]),
        ("open_d", [38, 45, 50, 54, 57, 62]),
    ],
)
def test_open_strings_of_other_tunings(name, open_strings):
    assert [Neck(name).tuned(s) for s in (6, 5, 4, 3, 2, 1)] == open_strings
    raw, other = sounding(name, shape=dict.fromkeys(range(1, 7), 0))
    made = build_tab(raw, other, MEASURES, BEATS, tuning=name)
    [(_, notes)] = columns(made.bars[0])[0]
    assert notes == [(s, 0) for s in range(1, 7)]


def test_notes_below_the_capo_are_left_out_and_counted():
    raw = heard((0, 6, 1, 0.4), (0.5, 5, 5, 0.4))  # F2, then D3
    made = build_tab(raw, None, MEASURES, BEATS, capo=3)
    assert columns(made.bars[0])[0] == [(24, [(5, 2)])]
    assert (made.notes, made.left_out) == (1, 1)


def test_drop_d_is_also_recognised_above_a_capo():
    raw = heard((3.0, 5, 5, 0.4))
    low = [(40, 0.5 * i, 0.5 * i + 0.4) for i in range(6)]  # D strings, two frets up
    assert build_tab(raw, second(*low), MEASURES, BEATS, capo=2).neck == Neck("drop_d", 2)
    assert build_tab(raw, second(*low), MEASURES, BEATS).neck == Neck("standard", 0)


# A C chord, from the low strings to the high ones: (string, fret, pitch).
C_CHORD = [(5, 3, 48), (4, 2, 52), (3, 0, 55), (2, 1, 60)]


def rolled(start, apart, strings=C_CHORD):
    return [(start + i * apart, s, f, 0.5) for i, (s, f, _) in enumerate(strings)]


@pytest.mark.parametrize("apart", [0.0, 0.015, 0.04])
def test_a_strummed_chord_is_one_column(apart):
    bars, count, *_ = tab(heard(*rolled(0.5, apart), (1.0, 1, 0, 0.4)))
    assert count == 5
    assert columns(bars[0])[0] == [(24, [(2, 1), (3, 0), (4, 2), (5, 3)]), (48, [(1, 0)])]


def test_a_strum_says_which_way_the_hand_went():
    def sign(raw):
        struck = [c for c in tab(raw)[0][0].content if c.notes and not c.notes[0].tied]
        return struck[0].strum

    assert sign(heard(*rolled(0.5, 0.03))) == "down"
    assert sign(heard(*rolled(0.5, 0.03, C_CHORD[::-1]))) == "up"
    assert sign(heard(*rolled(0.5, 0.0))) is None  # plucked, or too fast to tell


def test_a_slow_roll_that_one_model_reports_three_times_is_one_chord():
    # Beats of 0.8 s. Guitab hears the strings one by one, MuScriptor the whole chord, repeatedly.
    beats = np.arange(9) * 0.8
    measures = [Measure(number=i + 1, start=i * 3.2, end=(i + 1) * 3.2, beats=4) for i in range(2)]
    chord = [(pitch, at, at + 0.5) for at in (0.8, 0.94, 1.08) for *_, pitch in C_CHORD]
    raw = heard(*rolled(0.8, 0.09), (1.6, 1, 0, 0.4))
    made = build_tab(raw, second(*chord, (64, 1.6, 2.0)), measures, beats)
    struck = [c for c in made.bars[0].content if c.notes and not c.notes[0].tied]
    assert [len(c.notes) for c in struck] == [4, 1]
    assert struck[0].strum == "down" and all(n.sure for n in struck[0].notes)


def test_a_chord_that_is_really_struck_again_stays():
    # Sixteenths at 120 BPM: both models hear every string twice.
    twice = [*rolled(0.5, 0.0), *rolled(0.625, 0.0)]
    other = second(*[(p, at, at + 0.1) for at in (0.5, 0.625) for *_, p in C_CHORD])
    bars, count, *_ = tab(heard(*twice), other)
    assert count == 8 and [at for at, _ in columns(bars[0])[0]] == [24, 30]


def test_fast_single_notes_are_not_a_strum():
    # Thirty-second notes at 60 BPM, one string after the other: too even and too slow for a strum.
    beats = np.arange(9.0)
    measures = [Measure(number=i + 1, start=i * 4, end=(i + 1) * 4, beats=4) for i in range(2)]
    places = [(5, 3), (4, 2), (3, 0), (2, 1), (1, 0), (2, 1), (3, 0), (4, 2)]
    raw = heard(*[(1 + i / 8, s, f, 0.1) for i, (s, f) in enumerate(places)])
    made = build_tab(raw, None, measures, beats)
    assert [at for at, _ in columns(made.bars[0])[0]] == [24 + 3 * i for i in range(8)]
