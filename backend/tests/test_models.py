"""Real inference through the whole app, on nonmusical signals.

These prove timing and wiring. They say nothing about accuracy on real music.
"""

import numpy as np
import pytest
import signals

from guitar_ai.config import PROJECT_ROOT
from guitar_ai.models.registry import DEFAULT_MODEL, MODELS
from guitar_ai.models.weights import is_installed

pytestmark = pytest.mark.model


@pytest.fixture(autouse=True)
def needs_weights():
    for model_id in DEFAULT_MODEL.values():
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
    assert result[0]["end"] == pytest.approx(3.1, abs=0.06)
    assert result[1]["end"] == pytest.approx(5.8, abs=0.06)
    assert result[-1]["end"] == pytest.approx(9.2, abs=0.01)
