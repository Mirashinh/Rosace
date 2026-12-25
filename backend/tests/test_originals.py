"""A recording of GuitarSet gets its own tab, and no other recording does."""

import numpy as np
import pytest
import signals
from test_review import lab  # noqa: F401  (a fixture)

from guitar_ai.analysis import originals
from guitar_ai.analysis.fingerprint import FINER, compare, fingerprint
from guitar_ai.analysis.originals import Match, _clips, recognise, write_original

RATE = signals.RATE


def music(seed, seconds=16.0):
    rng = np.random.default_rng(seed)
    times = np.sort(rng.uniform(0, seconds - 1, 50))
    return signals.plucks([(int(rng.integers(40, 80)), float(t)) for t in times], seconds)


def test_a_worse_copy_is_recognised_and_its_shift_is_measured():
    ours, rng = music(1), np.random.default_rng(0)
    copy = ours[round(0.5 * RATE) :] * 0.3
    copy = copy + rng.normal(0, 0.003, len(copy))
    likeness, later = compare(fingerprint(copy, RATE, FINER), fingerprint(ours, RATE))
    assert likeness > originals.SAME and later == pytest.approx(-0.5, abs=0.03)
    other, _ = compare(fingerprint(music(2), RATE, FINER), fingerprint(ours, RATE))
    assert other < 0.62


def test_every_clip_becomes_a_tab_with_nearly_every_note():
    clips = _clips()
    for clip in range(0, 360, 12):
        seconds = float(clips["seconds"][clip])
        made = write_original(Match(clip, 0.0, 1.0), seconds)
        total = clips["note_ends"][clip] - (clips["note_ends"][clip - 1] if clip else 0)
        assert made.tab.notes + made.tab.left_out == total
        assert made.tab.left_out <= 0.05 * total
        far = 0
        for bar in made.tab.bars:
            for column in bar.content:
                strings = [note.string for note in column.notes]
                assert len(set(strings)) == len(strings)
                far += sum(not n.tied and abs(column.start - n.time) > 0.1 for n in column.notes)
        # Written where it was played, so the cursor and "Hear the tab" fit the sound. Only
        # ornaments in a crowded beat have to move over.
        assert far <= 0.04 * total


def test_a_shifted_copy_shifts_the_whole_tab():
    seconds = float(_clips()["seconds"][0])
    plain, late = (write_original(Match(0, by, 1.0), seconds + by) for by in (0.0, 1.0))
    assert [b.start + 1 for b in plain.tab.bars] == pytest.approx([b.start for b in late.tab.bars])
    cut = write_original(Match(0, -1.0, 1.0), seconds - 1)
    assert 0 <= cut.tab.bars[0].start < 1 and cut.chords[0].start == 0
    assert cut.tab.notes < plain.tab.notes


def test_songs_of_another_length_are_not_even_read(tmp_path):
    assert recognise(tmp_path / "does not exist.flac", 200.0) is None


def test_the_app_shows_an_original_apart_from_a_generated_tab(lab, monkeypatch):  # noqa: F811
    lab.add_song()  # 32 seconds of something else
    url = f"/songs/{lab.song}/original"
    assert lab.get(url) is None
    monkeypatch.setattr(originals, "recognise", lambda *_: pytest.fail("listened twice"))
    assert lab.get(url) is None

    generated = lab.tab("combined")
    songs = lab.client.app.state.services.store.originals
    songs._remember(lab.song, Match(7, 0.0, 0.9))
    found = lab.get(url)
    assert found["source"] == "GuitarSet" and found["clip"] == str(_clips()["names"][7])
    assert found["tab"]["notes"] > 0 and found["chords"][0]["root"]
    assert lab.tab("combined") == generated
