"""Videos: the picture and the canonical audio must share one time line."""

import io
import json
import sqlite3
import subprocess

import numpy as np
import pytest
import signals
import soundfile as sf

from guitar_ai import library, youtube
from guitar_ai.audio import AudioError
from guitar_ai.db import SCHEMA_VERSION, Database

FLASHES = [0.5, 1.5, 2.5]


def import_path(client, path):
    response = client.post("/api/songs", files={"file": (path.name, path.read_bytes())})
    assert response.status_code == 201, response.text
    return response.json()["song"]


def click_times(client, song):
    audio, rate = sf.read(io.BytesIO(client.get(f"/api/songs/{song['id']}/audio").content))
    loud = np.flatnonzero(np.abs(audio) > 0.2) / rate
    return loud[np.diff(loud, prepend=-1) > 0.3]


@pytest.mark.parametrize("sound_starts", [0, 1.2])
@pytest.mark.parametrize("codec", ["libx264", "mpeg4"])  # copied, and converted
def test_picture_and_sound_share_one_time_line(client, settings, tmp_path, sound_starts, codec):
    path = signals.video(tmp_path / "v.mp4", FLASHES, 3.5, sound_starts=sound_starts, codec=codec)
    song = import_path(client, path)
    assert song["has_video"] and song["format"] == "MP4"
    heard = [t for t in FLASHES if t >= sound_starts]
    assert click_times(client, song) == pytest.approx(heard, abs=0.005)
    picture = settings.library_dir / song["id"] / "video.mp4"
    assert signals.bright_frames(picture) == pytest.approx(FLASHES, abs=0.034)  # one frame


def test_browsers_can_seek_in_the_video(client, tmp_path):
    song = import_path(client, signals.video(tmp_path / "v.mp4", FLASHES, 3))
    part = client.get(f"/api/songs/{song['id']}/video", headers={"Range": "bytes=0-99"})
    assert (part.status_code, len(part.content)) == (206, 100)
    assert part.headers["content-type"] == "video/mp4"


def test_cover_art_is_not_a_video(client, tmp_path):
    tone = signals.write(tmp_path / "t.wav", signals.tone([220], 1))
    subprocess.run(
        ["ffmpeg", "-v", "error", "-i", tone, "-f", "lavfi", "-i", "color=red:s=64x64:d=1"]
        + ["-map", "0:a", "-map", "1:v", "-frames:v", "1", "-c:v", "mjpeg"]
        + ["-disposition:v", "attached_pic", tmp_path / "cover.m4a"],
        check=True,
    )
    song = import_path(client, tmp_path / "cover.m4a")
    assert (song["has_video"], song["format"]) == (False, "M4A")
    assert client.get(f"/api/songs/{song['id']}/video").status_code == 404


def test_silent_video_is_refused(client, settings, tmp_path):
    path = signals.video(tmp_path / "v.mp4", FLASHES, 3)
    subprocess.run(
        ["ffmpeg", "-v", "error", "-i", path, "-an", "-c", "copy", tmp_path / "mute.mp4"],
        check=True,
    )
    content = (tmp_path / "mute.mp4").read_bytes()
    response = client.post("/api/songs", files={"file": ("mute.mp4", content)})
    assert (response.status_code, response.json()["detail"]) == (
        422,
        "This file contains no audio.",
    )
    assert list(settings.library_dir.iterdir()) == []


# -- YouTube links. The network is never used here. ---------------------------

LINK = "https://www.youtube.com/watch?v=aqz-KE-bpKQ"


@pytest.mark.parametrize(
    "link",
    [
        LINK,
        " youtube.com/watch?v=aqz-KE-bpKQ&list=PL123&t=30s ",
        "https://youtu.be/aqz-KE-bpKQ?si=tracking",
        "https://m.youtube.com/shorts/aqz-KE-bpKQ",
        "https://music.youtube.com/watch?v=aqz-KE-bpKQ",
    ],
)
def test_every_kind_of_link_becomes_one_address(link):
    assert youtube.watch_url(link) == LINK


@pytest.mark.parametrize(
    "link",
    [
        "https://evil.example/watch?v=aqz-KE-bpKQ",
        "https://youtube.com.evil.example/watch?v=aqz-KE-bpKQ",
        "file:///etc/hosts",
        "https://www.youtube.com/playlist?list=PL123",
        "https://www.youtube.com/watch?v=--exec",
        "http://[",
        "hello",
    ],
)
def test_other_links_are_refused(client, link):
    response = client.post("/api/songs/youtube", json={"url": link})
    assert response.status_code == 422


@pytest.fixture
def fake_download(client, settings, tmp_path, monkeypatch):
    calls = []

    def download(url, folder, progress):
        calls.append(url)
        progress("Downloading", 0.5)
        path = signals.video(folder / "source.mp4", FLASHES, 3)
        return youtube.Download(path, "A lesson", "A teacher")

    monkeypatch.setattr(library, "download", download)
    object.__setattr__(client.app.state.services.library.settings, "offline", False)
    return calls


def lines(response):
    return [json.loads(line) for line in response.text.splitlines()]


def test_a_link_becomes_a_song_once(client, fake_download):
    first = lines(client.post("/api/songs/youtube", json={"url": LINK}))
    assert first[0] == {"stage": "Downloading", "progress": 0.5}
    song = first[-1]["song"]
    assert (song["title"], song["artist"], song["has_video"]) == ("A lesson", "A teacher", True)
    assert song["source_url"] == LINK

    again = lines(client.post("/api/songs/youtube", json={"url": "youtu.be/aqz-KE-bpKQ"}))
    assert again[-1]["already_in_library"] and again[-1]["song"]["id"] == song["id"]
    assert fake_download == [LINK]  # not downloaded a second time


def test_a_failed_download_explains_itself(client, settings, fake_download, monkeypatch):
    def fail(*_):
        raise AudioError("This video is private.")

    monkeypatch.setattr(library, "download", fail)
    response = client.post("/api/songs/youtube", json={"url": LINK})
    assert lines(response)[-1] == {"error": "This video is private."}
    assert list(settings.library_dir.iterdir()) == []


def test_a_cancelled_import_leaves_nothing_behind(client, settings, fake_download):
    songs = client.app.state.services.library
    stages = []

    def progress(stage, _):
        stages.append(stage)
        if stages.count("Preparing picture and sound") == 2:  # everything ready, not yet saved
            raise youtube.ImportCancelled

    with pytest.raises(youtube.ImportCancelled):
        songs.import_youtube(LINK, progress)
    assert songs.list() == [] and list(settings.library_dir.iterdir()) == []


def test_offline_mode_refuses_links(client):
    response = client.post("/api/songs/youtube", json={"url": LINK})
    assert "turned off" in lines(response)[-1]["error"]


def test_a_library_from_before_tunings_keeps_its_songs(tmp_path):
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as db:
        db.execute(
            "CREATE TABLE songs (id TEXT PRIMARY KEY, title TEXT NOT NULL,"
            " has_video INTEGER NOT NULL DEFAULT 0, source_url TEXT)"
        )
        db.execute("INSERT INTO songs VALUES ('a', 'Old song', 1, 'https://example.org')")
        db.execute("PRAGMA user_version = 2")
    with Database(path).connect() as db:
        row = dict(db.execute("SELECT * FROM songs").fetchone())
        assert db.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
    assert row == {
        "id": "a",
        "title": "Old song",
        "has_video": 1,
        "source_url": "https://example.org",
        "tuning": "auto",
        "capo": 0,
    }


def test_a_library_from_before_videos_still_opens(tmp_path):
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE songs (id TEXT PRIMARY KEY, title TEXT NOT NULL)")
        db.execute("INSERT INTO songs VALUES ('a', 'Old song')")
        db.execute("PRAGMA user_version = 1")
    for _ in range(2):  # the second time there is nothing left to do
        with Database(path).connect() as db:
            row = dict(db.execute("SELECT * FROM songs").fetchone())
            assert row == {
                "id": "a",
                "title": "Old song",
                "has_video": 0,
                "source_url": None,
                "tuning": "auto",
                "capo": 0,
            }
