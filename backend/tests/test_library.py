import io

import numpy as np
import pytest
import signals
import soundfile as sf
from fastapi.testclient import TestClient

from rosace.main import create_app


@pytest.mark.parametrize("name", ["a.wav", "a.flac", "a.mp3", "a.m4a"])
def test_every_format_keeps_stereo_and_duration(client, add_song, name):
    song = add_song(signals.stereo_noise(3), name)
    assert song["format"] == name.split(".")[1].upper()
    assert song["channels"] == 2
    # Lossy formats may add up to a frame or two of padding.
    assert song["duration"] == pytest.approx(3, abs=0.06)

    audio, rate = sf.read(io.BytesIO(client.get(f"/api/songs/{song['id']}/audio").content))
    assert rate == signals.RATE
    left, right = audio.std(axis=0)
    assert left > 3 * right  # channels neither swapped nor merged


def test_peaks_cover_the_whole_recording(client, add_song):
    loud_second_half = signals.tone([200], 4) * np.repeat([0.1, 1.0], 2 * signals.RATE)
    song = add_song(loud_second_half)
    peaks = np.frombuffer(client.get(f"/api/songs/{song['id']}/peaks").content, np.int8)
    peaks = peaks.reshape(-1, 2)
    assert len(peaks) == 4 * 200
    assert np.abs(peaks[:395]).max() < 20 and peaks[405:].max() >= 126


def test_same_recording_is_not_imported_twice(client, add_song, tmp_path):
    song = add_song()
    content = (tmp_path / "tone.wav").read_bytes()
    again = client.post("/api/songs", files={"file": ("renamed.wav", content)}).json()
    assert again["already_in_library"] and again["song"]["id"] == song["id"]
    assert len(client.get("/api/songs").json()) == 1


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("notes.mp3", b"this is not audio"),
        ("empty.wav", b""),
        # ffmpeg must never follow file paths or URLs inside a playlist
        ("list.mp3", b"#EXTM3U\n#EXTINF:1,\nhttp://127.0.0.1:9/x.mp3\n"),
        ("concat.wav", b"ffconcat version 1.0\nfile /etc/hosts\n"),
    ],
)
def test_bad_files_are_refused_and_leave_nothing_behind(client, settings, name, content):
    response = client.post("/api/songs", files={"file": (name, content)})
    assert response.status_code == 422
    assert "readable" in response.json()["detail"]
    assert client.get("/api/songs").json() == []
    assert list(settings.library_dir.iterdir()) == []


def test_hostile_filename_stays_inside_the_library(client, settings, tmp_path):
    content = signals.write(tmp_path / "t.wav", signals.tone([220], 1)).read_bytes()
    song = client.post("/api/songs", files={"file": ("../../evil.wav", content)}).json()["song"]
    assert song["title"] == "evil"
    assert {p.name for p in settings.data_dir.iterdir()} <= {
        "library",
        "analysis",
        "rosace.db",
    }


def test_library_survives_a_restart(client, settings, add_song):
    song = add_song()
    client.patch(f"/api/songs/{song['id']}", json={"title": "Étude", "artist": "Me"})
    with TestClient(create_app(settings), base_url="http://127.0.0.1") as restarted:
        [found] = restarted.get("/api/songs").json()
        assert (found["title"], found["artist"]) == ("Étude", "Me")
        assert restarted.get(f"/api/songs/{song['id']}/audio").status_code == 200


def test_the_library_of_the_earlier_name_is_taken_over(settings, tmp_path, client, add_song):
    song = add_song()
    settings.database.rename(settings.data_dir / "guitar_ai.db")
    with TestClient(create_app(settings), base_url="http://127.0.0.1") as renamed:
        assert [s["id"] for s in renamed.get("/api/songs").json()] == [song["id"]]
    assert not (settings.data_dir / "guitar_ai.db").exists()


def test_delete_removes_files(client, settings, add_song):
    song = add_song()
    assert client.delete(f"/api/songs/{song['id']}").status_code == 204
    assert list(settings.library_dir.iterdir()) == []
    assert client.get(f"/api/songs/{song['id']}/audio").status_code == 404


def test_other_websites_are_refused(client):
    assert client.get("/api/songs", headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.get("/api/songs", headers={"Host": "evil.example"}).status_code == 403
    assert client.get("/api/songs", headers={"Origin": "http://localhost:5173"}).status_code == 200


def test_websites_cannot_show_or_load_the_app(client):
    page = client.get("/api/health")
    assert page.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in page.headers["content-security-policy"]
    # A picture on a website sends no origin, only where the request comes from.
    picture = {"sec-fetch-site": "cross-site", "sec-fetch-dest": "image"}
    refused = client.get("/api/songs", headers=picture)
    assert refused.status_code == 403 and refused.headers["x-frame-options"] == "DENY"
    link = {"sec-fetch-site": "cross-site", "sec-fetch-dest": "document"}
    assert client.get("/api/health", headers=link).status_code == 200
    assert client.get("/docs").status_code == 404
