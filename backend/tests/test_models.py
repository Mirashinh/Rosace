"""Real inference through the whole app, on nonmusical signals.

These prove timing and wiring. They say nothing about accuracy on real music.
"""

import io

import numpy as np
import pytest
import signals
import soundfile as sf

from rosace.config import PROJECT_ROOT
from rosace.models.registry import DEFAULT_MODEL, MODELS, create_adapter
from rosace.models.weights import is_installed
from rosace.music.strums import find_strokes, read_strums
from rosace.schemas import Measure
from rosace.tab.hearing import combine

pytestmark = pytest.mark.model


@pytest.fixture(autouse=True)
def needs_weights():
    for model_id in (DEFAULT_MODEL["beats"], DEFAULT_MODEL["chords"]):
        if not is_installed(MODELS[model_id], PROJECT_ROOT / "weights"):
            pytest.skip(f"{model_id} weights are not downloaded")


@pytest.mark.parametrize("model_id", [m.id for m in MODELS.values() if m.kind == "beats"])
def test_beats_land_on_the_clicks(client, add_song, wait_for, model_id):
    if not is_installed(MODELS[model_id], PROJECT_ROOT / "weights"):
        pytest.skip(f"{model_id} weights are not downloaded")
    times = 0.5 + np.arange(48) * 0.625  # 96 BPM
    song = add_song(signals.clicks(times, np.arange(48) % 4 == 0, 32))
    client.post(
        f"/api/songs/{song['id']}/analyze", json={"kinds": ["beats"], "models": {"beats": model_id}}
    )
    wait_for(song["id"], "done")
    result = client.get(f"/api/songs/{song['id']}/beats").json()
    found = np.array([b["time"] for b in result["beats"]])
    distance = np.abs(times[:, None] - found).min(axis=1)
    assert (distance < 0.05).mean() > 0.95
    assert result["tempo"]["bpm"] == pytest.approx(96, abs=1.5)
    assert all(0 <= b["confidence"] <= 1 for b in result["beats"])
    assert result["run"]["model_id"] == model_id
    assert result["run"]["process_seconds"] > 0


def test_chord_changes_land_on_the_change(client, add_song, wait_for):
    def triad(*midi):
        return [440 * 2 ** ((m - 69) / 12) * h for m in midi for h in (1, 2, 3)]

    lengths = [3.1, 2.7, 3.4]
    chords = [triad(48, 55, 60, 64), triad(45, 52, 57, 60), triad(43, 50, 55, 59)]
    parts = [signals.tone(c, s) for c, s in zip(chords, lengths, strict=True)]
    song = add_song(np.concatenate(parts))
    client.post(f"/api/songs/{song['id']}/analyze", json={"kinds": ["chords"]})
    wait_for(song["id"], "done")
    result = client.get(f"/api/songs/{song['id']}/chords").json()["chords"]
    assert [c["label"] for c in result] == ["C:maj", "A:min", "G:maj"]
    assert result[-1]["end"] == pytest.approx(9.2, abs=0.01)
    # The levels move changes to beats, so the timing of the model itself is in its raw scores.
    _, raw = client.app.state.services.store._active(song["id"], "chords")
    heard = raw["labels"][raw["scores"].argmax(axis=1)]
    first_minor, first_g = (raw["boundaries"][np.argmax(heard == c)] for c in ("A:min", "G:maj"))
    assert first_minor == pytest.approx(3.1, abs=0.1)
    assert first_g == pytest.approx(5.8, abs=0.1)


@pytest.mark.parametrize("rate", [44100, 48000])  # the model's own rate, and one to convert
def test_stems_line_up_and_add_up_to_the_recording(client, settings, add_song, wait_for, rate):
    if not is_installed(MODELS[DEFAULT_MODEL["stems"]], PROJECT_ROOT / "weights"):
        pytest.skip("Demucs weights are not downloaded")
    times = 0.3 + np.arange(20) * 0.5
    clicks = signals.clicks(times, np.arange(20) % 4 == 0, 10.7, rate)
    left = signals.tone([110, 220, 330], 10.7, rate) * 0.4 + clicks * 0.5
    song = add_song(np.stack([left, clicks * 0.5], axis=1), rate=rate)
    url = f"/api/songs/{song['id']}"
    client.post(f"{url}/analyze", json={"kinds": ["stems"]})
    wait_for(song["id"], "done")
    result = client.get(f"{url}/stems").json()
    assert set(result["stems"]) == {"vocals", "guitar", "bass", "drums", "piano", "other"}

    def read(path):
        audio, found = sf.read(io.BytesIO(client.get(path).content), dtype="float32")
        assert found == rate
        return audio

    recording = read(f"{url}/audio")
    stems = [read(f"{url}/stems/{name}/audio") for name in result["stems"]]
    assert {s.shape for s in stems} == {recording.shape}
    assert np.abs(sum(stems) - recording).max() < 1e-4  # exact, up to 16-bit rounding

    # "Rest" would hide a shift, so look at what the model itself returned.
    [folder] = settings.analysis_dir.iterdir()
    own = sum(sf.read(folder / f"{n}.flac")[0] for n in result["stems"])[:, 0]
    lags = range(-200, 201)
    middle = slice(rate, 5 * rate)
    match = [np.dot(np.roll(own, -lag)[middle], recording[middle, 0]) for lag in lags]
    assert abs(lags[int(np.argmax(match))]) <= 1


@pytest.mark.parametrize("separator", [m.id for m in MODELS.values() if m.kind == "stems"])
def test_every_separator_fills_the_mixer(client, add_song, wait_for, separator):
    if not is_installed(MODELS[separator], PROJECT_ROOT / "weights"):
        pytest.skip(f"{separator} weights are not downloaded")
    song = add_song(signals.stereo_noise(4) + signals.plucks([(57, 1.0)], 4)[:, None])
    url = f"/api/songs/{song['id']}"
    client.post(f"{url}/analyze", json={"kinds": ["stems"], "models": {"stems": separator}})
    wait_for(song["id"], "done")
    recording, _ = sf.read(io.BytesIO(client.get(f"{url}/audio").content))
    names = client.get(f"{url}/stems").json()["stems"]
    stems = [sf.read(io.BytesIO(client.get(f"{url}/stems/{n}/audio").content))[0] for n in names]
    assert np.abs(sum(stems) - recording).max() < 1e-3


@pytest.mark.parametrize("kind", ["tab", "notes"])
def test_plucked_notes_are_found_on_time(tmp_path, kind):
    spec = MODELS[DEFAULT_MODEL[kind]]
    if not is_installed(spec, PROJECT_ROOT / "weights"):
        pytest.skip(f"{spec.id} weights are not downloaded")
    scale = [(p, 0.5 + 0.5 * i) for i, p in enumerate([48, 50, 52, 53, 55, 57, 59, 60])]
    path = signals.write(tmp_path / "scale.wav", signals.plucks(scale, 5))
    adapter = create_adapter(spec)
    adapter.load(PROJECT_ROOT / "weights" / spec.weights.filename, spec.device)
    raw = adapter.predict(path, lambda *_: None)
    if kind == "tab":
        found = [(n.pitch, n.onset) for n in combine(raw, None)]
    else:
        found = list(zip(raw.pitch, raw.onset, strict=True))
    # MuScriptor learned from real music: it hears when synthetic plucks start, not which they are.
    hits = [
        any((p == q or kind == "notes") and abs(t - u) < 0.05 for q, u in found) for p, t in scale
    ]
    assert sum(hits) >= 7, found


def test_strokes_are_told_apart_but_picking_is_not(tmp_path):
    """Known strums: low strings first going down, high strings first going up.

    The hand goes down on each beat and up between them, as usual. On synthetic strums without
    such a pattern the model is right about half the time: it partly guesses from the rhythm.
    """
    spec = MODELS[DEFAULT_MODEL["strums"]]
    if not is_installed(spec, PROJECT_ROOT / "weights"):
        pytest.skip(f"{spec.id} weights are not downloaded")
    chord = [43, 47, 50, 55, 59, 67]
    strums = [(1 + 0.25 * i, "up" if i % 2 else "down") for i in range(16)]
    picks = [(7 + 0.3 * i, chord[i % 6]) for i in range(16)]
    notes = [(p, time) for time, p in picks]
    for time, way in strums:
        strings = chord if way == "down" else chord[::-1][:4]
        notes += [(p, time + 0.015 * i) for i, p in enumerate(strings)]
    path = signals.write(tmp_path / "strums.wav", signals.plucks(notes, 13) * 0.3)
    adapter = create_adapter(spec)
    adapter.load(PROJECT_ROOT / "weights" / spec.weights.filename, spec.device)
    found = find_strokes(adapter.predict(path, lambda *_: None))
    near = [min(found, key=lambda s: abs(s.time - time)) for time, _ in strums]
    assert all(abs(s.time - time) < 0.05 for s, (time, _) in zip(near, strums, strict=True))
    right = sum(s.direction == way for s, (_, way) in zip(near, strums, strict=True))
    assert right >= 14, near
    # It reports the picked notes too. Only the number of strings gives them away.
    assert sum(s.time > 6.8 for s in found) >= 12
    bars = [
        Measure(number=1, start=0.9, end=6.6, beats=4),
        Measure(number=2, start=6.6, end=13, beats=4),
    ]
    reading = read_strums(found, [time for _, time in notes], bars)
    assert [p.first_bar for p in reading.passages] == [1]
