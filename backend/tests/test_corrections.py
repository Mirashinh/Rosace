"""What the owner corrects holds, whatever the tab around it becomes."""

import numpy as np
import pytest
from pydantic import ValidationError
from test_review import lab, struck  # noqa: F401  (lab is a fixture)
from test_tab import BEAT, BEATS, MEASURES, columns, heard, second

from rosace.schemas import Correction
from rosace.tab import arrange, write_tab
from rosace.tab.corrections import correct
from rosace.tab.parts import TICKS

# The 1 of bar 1 is a C on string 5, beat 2 an E on string 4, bar 2 starts with a G on string 3.
RAW = heard((0.0, 5, 3, 0.4), (0.5, 4, 2, 0.4), (2.0, 3, 0, 0.4))
C, E, G = 48, 52, 55


def tab(*corrections, raw=RAW, other=None, measures=MEASURES, beats=BEATS, **setup):
    draft = arrange(raw, other, measures, beats, **setup)
    before = write_tab(draft, measures, beats)
    groups, lost = correct(draft.groups, list(corrections), draft.neck, measures, beats)
    assert write_tab(draft, measures, beats) == before, "the draft must never change"
    draft.groups[:] = groups
    bars = write_tab(draft, measures, beats).bars
    for bar in bars:
        assert columns(bar)[1] == bar.beats * TICKS, "every bar must stay exactly full"
    return bars, lost


def notes(bars):
    return [columns(bar)[0] for bar in bars]


def test_a_wrong_note_is_replaced_and_the_others_stay():
    bars, _ = tab(Correction(time=0.5, pitch=E, to_pitch=53, to_string=4))
    assert notes(bars)[:2] == [[(0, [(5, 3)]), (24, [(4, 3)])], [(0, [(3, 0)])]]
    assert [n.correction for column in bars[0].content for n in column.notes] == [None, 0]


def test_notes_can_go_move_and_be_added():
    bars, _ = tab(
        Correction(time=0.0, pitch=C),
        Correction(time=0.5, pitch=E, to_pitch=E, to_string=5),  # the same pitch elsewhere
        Correction(time=1.125, to_pitch=60, to_string=2),  # the second sixteenth of beat 3
        Correction(time=2.0, pitch=G, to_time=2.5, to_pitch=G, to_string=3),
    )
    assert notes(bars)[:2] == [[(24, [(5, 7)]), (54, [(2, 1)])], [(24, [(3, 0)])]]


def test_two_notes_can_trade_strings():
    raw = heard((0.0, 2, 5, 0.4), (0.0, 1, 3, 0.4))  # an E and a G
    bars, lost = tab(
        Correction(time=0.0, pitch=64, to_pitch=67, to_string=2),
        Correction(time=0.0, pitch=67, to_pitch=64, to_string=1),
        raw=raw,
    )
    assert notes(bars)[0] == [(0, [(1, 0), (2, 8)])] and lost == 0


def test_the_same_pitch_on_another_string_stays():
    raw = heard((0.0, 2, 8, 0.4), (0.0, 3, 7, 0.4))  # a G and a D
    bars, _ = tab(Correction(time=0.0, pitch=62, to_pitch=67, to_string=3), raw=raw)
    assert notes(bars)[0] == [(0, [(2, 8), (3, 12)])]


def test_a_correction_holds_when_the_models_hear_something_else():
    fixed = Correction(time=0.5, pitch=E, to_pitch=53, to_string=4)
    # A new separation: the wrong note is gone, or already right, or on the same string.
    for played in [(), ((0.52, 4, 3, 0.4),), ((0.49, 4, 5, 0.4),)]:
        bars, lost = tab(fixed, raw=heard((0.0, 5, 3, 0.4), *played))
        assert notes(bars)[0] == [(0, [(5, 3)]), (24, [(4, 3)])] and lost == 0


def test_a_correction_keeps_its_pitch_in_another_tuning():
    fixed = Correction(time=0.5, pitch=E, to_pitch=53, to_string=4)
    assert notes(tab(fixed, tuning="half_down")[0])[0][1] == (24, [(4, 4)])
    # With a capo on fret 4 there is no F on string 4, but there is one on string 5.
    assert notes(tab(fixed, capo=4)[0])[0][-1] == (24, [(5, 4)])


def test_a_correction_that_fits_nowhere_is_counted():
    outside = Correction(time=8.7, to_pitch=60, to_string=2)
    below = Correction(time=1.0, to_pitch=30, to_string=6)
    bars, lost = tab(outside, below)
    assert lost == 2 and notes(bars) == notes(tab()[0])


def test_a_new_note_in_a_triplet_follows_the_triplet():
    third = BEAT / 3
    raw = heard(*[(0.5 + i * third, 3, i, 0.12) for i in range(3)], (1.0, 3, 5, 0.4))
    last = 0.5 + 2 * third
    bars, _ = tab(
        Correction(time=last, pitch=G + 2), Correction(time=last, to_pitch=59, to_string=2), raw=raw
    )
    assert [at for at, _ in notes(bars)[0]] == [24, 32, 40, 48]


def test_a_copied_triplet_stays_a_triplet():
    third = BEAT / 3
    copied = [Correction(time=2.5 + i * third, to_pitch=60 + i, to_string=2) for i in range(3)]
    bars, lost = tab(*copied)
    assert [at for at, _ in notes(bars)[1]] == [0, 24, 32, 40] and lost == 0


@pytest.mark.parametrize("seed", range(8))
def test_any_correction_leaves_full_bars_and_possible_chords(seed):
    rng = np.random.default_rng(seed)
    times = np.sort(rng.uniform(0, 8, 40))
    raw = heard(*[(t, int(rng.integers(1, 7)), int(rng.integers(0, 12)), 0.2) for t in times])
    pitches = rng.integers(40, 80, 40)
    other = second(*[(p, t, t + 0.2) for p, t in zip(pitches, times, strict=True)])
    drafted = write_tab(arrange(raw, other, MEASURES, BEATS), MEASURES, BEATS)
    some = [n for bar in drafted.bars for column in bar.content for n in column.notes if not n.tied]
    corrections = []
    for note in some[::2]:
        change = {"to_pitch": int(rng.integers(45, 75)), "to_string": int(rng.integers(1, 7))}
        pitch = drafted.neck.tuned(note.string) + note.fret
        what = [{}, change, change | {"to_time": float(rng.uniform(0, 8))}][rng.integers(3)]
        corrections.append(Correction(time=note.time, pitch=pitch, **what))
        corrections.append(Correction(time=float(rng.uniform(0, 8)), **change))
    bars, lost = tab(*corrections, raw=raw, other=other)
    shown = {n.correction for b in bars for c in b.content for n in c.notes} - {None}
    assert len(shown) + lost == sum(c.to_pitch is not None for c in corrections)
    for bar in bars:
        for _, column in columns(bar)[0]:
            assert len({string for string, _ in column}) == len(column)
            assert all(0 <= fret <= 19 for _, fret in column)


def test_nonsense_is_refused():
    for wrong in [{}, {"to_pitch": 60}, {"pitch": 60, "to_string": 3}, {"pitch": 60, "time": -1}]:
        with pytest.raises(ValidationError):
            Correction(**({"time": 1.0} | wrong))


def test_corrections_are_saved_and_can_be_hidden(lab):  # noqa: F811
    lab.add_song()
    url = f"/api/songs/{lab.song}"

    def save(corrections, status=200, **query):
        body = {"corrections": corrections}
        answer = lab.client.put(f"{url}/corrections", json=body, params=query)
        assert answer.status_code == status
        return answer.json()

    draft = lab.tab("combined")
    first = draft["bars"][0]["content"][0]["notes"][0]
    pitch = draft["tuning"][first["string"] - 1] + first["fret"]
    gone = {"time": first["time"], "pitch": pitch}
    after = save([gone])
    assert after["corrected"] and after["notes"] == draft["notes"] - 1
    assert after["corrections"][0]["pitch"] == pitch
    assert lab.tab("combined") == after

    hidden = lab.get(f"/songs/{lab.song}/tab", corrected="false")
    assert struck(hidden) == struck(draft) and len(hidden["corrections"]) == 1
    assert lab.tab("guitab")["corrected"]
    # An AI review keeps seeing the draft, so it stays valid.
    assert lab.get(f"/songs/{lab.song}/review")["passages"][0]["notes"] > 0

    save([{"time": 1.0}], 422)
    assert len(lab.tab()["corrections"]) == 1, "a refused list must not replace the saved one"
    assert struck(save([])) == struck(draft)
