"""Queue, cache and failure handling, with a stand-in for the model process."""

import sys
import textwrap
import time
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from rosace.analysis import jobs as jobs_module
from rosace.analysis.store import cache_key
from rosace.config import Settings
from rosace.main import create_app
from rosace.models.registry import DEFAULT_MODEL, MODELS
from rosace.models.weights import WeightsError, ensure_weights

FAKE_OK = """
import json, sys, numpy as np
from pathlib import Path
from rosace.analysis.raw import save_raw
from rosace.models.base import RawBeats, RawChords, RawNotes, RawStems, RawStrums, RawTab
request = json.loads(sys.stdin.readline())
with open(Path(request["weights_dir"]) / "calls.txt", "a") as log:
    log.write(request["model_id"] + "\\n")
if "guitab" in request["model_id"]:
    assert request["audio"].endswith("guitar.flac")
    frets, onsets = np.zeros((300, 6, 21), "f2"), np.zeros((300, 6), "f2")
    frets[:, :, 0] = 1
    frets[43:60, 1, 0], frets[43:60, 1, 4], onsets[43, 1] = 0, 1, 1
    raw = RawTab(frets, onsets, 86.13)
elif "muscriptor" in request["model_id"]:
    raw = RawNotes(np.array([48]), np.array([0.5]), np.array([0.7]))
elif "klangio" in request["model_id"]:
    assert request["audio"].endswith("guitar.flac")
    raw = RawStrums(np.zeros((300, 3), "f4"), 100)
elif "demucs" in request["model_id"] or "roformer" in request["model_id"]:
    names = ["vocals", "guitar", "bass", "drums", "piano", "other"]
    raw = RawStems(44100, {n: np.full((3 * 44100, 1), 0.01, "f4") for n in names})
elif "beat" in request["model_id"]:
    t = np.arange(6) * 0.5
    raw = RawBeats(t, t[::3])
else:
    raw = RawChords(np.eye(2, dtype="f4")[[0, 0, 1]] * 9, ["C:maj", "N"], np.arange(4.0))
print(json.dumps({"event": "progress", "stage": "Working", "fraction": 0.5}), flush=True)
save_raw(Path(request["folder"]), raw, Path(request["audio"]))
cost = dict(audio_seconds=3, load_seconds=0.1, process_seconds=0.2, peak_memory_mb=1)
print(json.dumps({"event": "done", **cost}), flush=True)
"""


@pytest.fixture
def settings(tmp_path):
    (tmp_path / "weights").mkdir()
    return Settings(tmp_path / "data", tmp_path / "weights", offline=True)


@pytest.fixture
def use_worker(monkeypatch, client):
    def use(code: str) -> None:
        command = [sys.executable, "-c", textwrap.dedent(code)]
        monkeypatch.setattr(client.app.state.services.jobs, "worker_command", command)

    return use


def analyze(client, song, **options):
    response = client.post(f"/api/songs/{song['id']}/analyze", json=options)
    assert response.status_code == 202, response.text
    return {job["kind"]: job for job in response.json()}


def calls(settings):
    log = settings.weights_dir / "calls.txt"
    return log.read_text().split() if log.exists() else []


def test_results_are_cached_and_survive_a_restart(client, settings, add_song, use_worker, wait_for):
    use_worker(FAKE_OK)
    song = add_song()
    assert client.get(f"/api/songs/{song['id']}/beats").json() is None
    analyze(client, song)
    wait_for(song["id"], "done")
    assert len(calls(settings)) == 2

    beats = client.get(f"/api/songs/{song['id']}/beats").json()
    assert beats["tempo"]["bpm"] == pytest.approx(120)
    assert beats["run"]["model_id"] == DEFAULT_MODEL["beats"]
    assert client.get("/api/songs").json()[0]["analyzed"] == ["beats", "chords"]

    again = analyze(client, song)
    assert all(job["status"] == "done" and job["from_cache"] for job in again.values())
    exact = client.get(f"/api/songs/{song['id']}/beats", params={"steady": False}).json()
    assert beats["steady"] and not exact["steady"]
    assert [b["time"] for b in exact["beats"]] == [0, 0.5, 1, 1.5, 2, 2.5]
    for level in ("simple", "beginner"):  # changing level never runs a model
        view = client.get(f"/api/songs/{song['id']}/chords", params={"level": level}).json()
        assert view["level"] == level and view["chords"]
    with TestClient(create_app(settings), base_url="http://127.0.0.1") as restarted:
        assert restarted.get(f"/api/songs/{song['id']}/beats").json() == beats
    assert len(calls(settings)) == 2


def test_rerun_is_selective_and_keeps_the_earlier_prediction(
    client, settings, add_song, use_worker, wait_for
):
    use_worker(FAKE_OK)
    song = add_song()
    analyze(client, song)
    wait_for(song["id"], "done")
    analyze(client, song, kinds=["chords"], force=True)
    wait_for(song["id"], "done")
    assert [c.split("-")[0] for c in calls(settings)] == ["beat", "chordmini", "chordmini"]
    assert len(list(settings.analysis_dir.iterdir())) == 3


def test_each_song_keeps_its_own_beat_model(client, settings, add_song, use_worker, wait_for):
    small, large = DEFAULT_MODEL["beats"], "beat-this-final0"

    def shown(song):
        return client.get(f"/api/songs/{song['id']}/beats").json()["run"]["model_id"]

    use_worker(FAKE_OK)
    song, other = add_song(), add_song(name="other.wav", samples=[0.1] * 44100)
    for each in (song, other):
        analyze(client, each, kinds=["beats"])
        wait_for(each["id"], "done")
    analyze(client, song, kinds=["beats"], models={"beats": large})
    wait_for(song["id"], "done")
    assert (shown(song), shown(other)) == (large, small)

    # Without a named model, a song keeps the one it uses, also when it runs again.
    assert analyze(client, song, kinds=["beats"])["beats"]["from_cache"]
    analyze(client, song, kinds=["beats"], force=True)
    wait_for(song["id"], "done")
    assert shown(song) == large
    assert calls(settings) == [small, small, large, large]

    # Going back uses the stored result, and a model that fails changes nothing.
    assert analyze(client, song, kinds=["beats"], models={"beats": small})["beats"]["from_cache"]
    use_worker("import os; os._exit(1)")
    analyze(client, other, kinds=["beats"], models={"beats": large})
    wait_for(other["id"], "failed")
    assert (shown(song), shown(other)) == (small, small)
    assert len(calls(settings)) == 4


def test_instruments_are_stored_and_deleted_with_the_song(
    client, settings, add_song, use_worker, wait_for
):
    use_worker(FAKE_OK)
    song = add_song()
    url = f"/api/songs/{song['id']}"
    assert client.get(f"{url}/stems").json() is None
    assert client.get(f"{url}/stems/guitar/audio").status_code == 404
    analyze(client, song, kinds=["stems"])
    wait_for(song["id"], "done")
    assert client.get(f"{url}/stems").json()["run"]["model_id"] == DEFAULT_MODEL["stems"]
    assert client.get(f"{url}/stems").json()["levels"]["guitar"] < -20  # the stand-in is quiet
    for name in ("guitar", "other"):
        assert client.get(f"{url}/stems/{name}/audio").status_code == 200
    assert len(client.get(f"{url}/stems/guitar/peaks").content) == 3 * 200 * 2
    assert client.get(f"{url}/stems/rest/audio").status_code == 422
    assert analyze(client, song, kinds=["stems"])["stems"]["from_cache"]
    assert client.delete(url).status_code == 204
    assert list(settings.analysis_dir.iterdir()) == []


def test_a_tab_belongs_to_the_separation_it_was_made_from(
    client, settings, add_song, use_worker, wait_for
):
    use_worker(FAKE_OK)
    song = add_song()
    demucs, roformer = DEFAULT_MODEL["stems"], "bs-roformer-sw"
    guitab, muscriptor = DEFAULT_MODEL["tab"], DEFAULT_MODEL["notes"]

    def tab():
        return client.get(f"/api/songs/{song['id']}/tab").json()

    def ran():
        return [c for c in calls(settings) if c != DEFAULT_MODEL["beats"]]

    # The guitar is separated first, without asking for it.
    analyze(client, song, kinds=["notes", "tab", "beats"])
    wait_for(song["id"], "done")
    assert ran() == [demucs, guitab, muscriptor]
    first = tab()
    assert (first["notes"], first["sure"], first["separator"]) == (1, 1, "Demucs 6 stems")
    assert first["bars"][0]["content"][1]["notes"][0]["fret"] == 3

    alone = client.get(f"/api/songs/{song['id']}/tab", params={"reading": "guitab"}).json()
    assert (alone["reading"], alone["second"], alone["notes"]) == ("guitab", None, 1)
    assert alone["has_second"]

    # Another separation has no tab yet. Going back finds the first one again.
    analyze(client, song, kinds=["stems"], models={"stems": roformer})
    wait_for(song["id"], "done")
    assert tab() is None
    analyze(client, song, kinds=["tab"])
    wait_for(song["id"], "done")
    assert tab()["separator"] == "BS-RoFormer SW" and tab()["second"] is None
    analyze(client, song, kinds=["stems"], models={"stems": demucs})
    assert tab() == first
    assert ran() == [demucs, guitab, muscriptor, roformer, guitab]


def test_strums_bring_what_they_are_read_with(client, settings, add_song, use_worker, wait_for):
    use_worker(FAKE_OK)
    song = add_song()
    url = f"/api/songs/{song['id']}"
    kinds = ("beats", "stems", "tab", "strums")
    analyze(client, song, kinds=["strums"])
    wait_for(song["id"], "done")
    assert calls(settings) == [DEFAULT_MODEL[kind] for kind in kinds]
    strums = client.get(f"{url}/strums").json()
    assert (strums["strokes"], strums["clean"]) == ([], False)
    analyze(client, song, kinds=["strums"], force=True)  # only the model itself runs again
    wait_for(song["id"], "done")
    assert len(calls(settings)) == 5
    # Strokes belong to the guitar they were heard in.
    analyze(client, song, kinds=["stems"], models={"stems": "bs-roformer-sw"})
    wait_for(song["id"], "done")
    assert client.get(f"{url}/strums").json() is None


def test_tuning_and_capo_belong_to_the_song_and_never_run_a_model(
    client, settings, add_song, use_worker, wait_for
):
    use_worker(FAKE_OK)
    song = add_song()
    url = f"/api/songs/{song['id']}"
    assert (song["tuning"], song["capo"]) == ("auto", 0)
    analyze(client, song, kinds=["tab", "beats"])
    wait_for(song["id"], "done")
    ran = calls(settings)

    def tab(on=client):
        found = on.get(f"{url}/tab").json()
        [note] = [n for bar in found["bars"] for b in bar["content"] for n in b["notes"]][:1]
        return found["tuning_name"], found["capo"], note["string"], note["fret"]

    assert tab() == ("standard", 0, 5, 3)  # the C on the A string
    assert client.patch(url, json={"capo": 2}).json()["capo"] == 2
    assert tab() == ("standard", 2, 5, 1)
    client.patch(url, json={"tuning": "open_g"})
    assert tab() == ("open_g", 2, 5, 3)
    assert client.patch(url, json={"title": "New name"}).json()["tuning"] == "open_g"
    for wrong in ({"capo": 10}, {"capo": -1}, {"tuning": "banjo"}):
        assert client.patch(url, json=wrong).status_code == 422
    with TestClient(create_app(settings), base_url="http://127.0.0.1") as restarted:
        assert tab(restarted) == ("open_g", 2, 5, 3)
    client.patch(url, json={"tuning": "auto", "capo": 0})
    assert tab() == ("standard", 0, 5, 3)
    assert calls(settings) == ran


def test_no_guitar_no_tab(client, add_song, use_worker, wait_for):
    use_worker("import os; os._exit(1)")
    song = add_song()
    analyze(client, song, kinds=["tab"])
    jobs = wait_for(song["id"], "failed")
    assert "separated first" in jobs["tab"]["error"]


def test_a_new_chord_model_does_not_invalidate_beats():
    beats, chords = (MODELS[DEFAULT_MODEL[k]] for k in ("beats", "chords"))
    before = cache_key(beats, "song"), cache_key(chords, "song")
    changed = [
        replace(chords, version="next"),
        replace(chords, adapter_version=99),
        replace(chords, config={"x": 1}),
        replace(chords, weights=replace(chords.weights, sha256="other")),
    ]
    assert cache_key(beats, "song") == before[0]
    assert len({before[1], *(cache_key(c, "song") for c in changed)}) == 5
    assert cache_key(chords, "song", ("stem",)) != before[1]


@pytest.mark.parametrize(
    ("code", "message"),
    [
        ("import os; os._exit(139)", "stopped unexpectedly"),
        ('print(\'{"event": "error", "message": "Out of memory"}\')', "Out of memory"),
        ("print('not json')", "Unexpected problem"),
    ],
)
def test_a_failing_model_is_reported_and_the_queue_continues(
    client, settings, add_song, use_worker, wait_for, code, message
):
    song = add_song()
    use_worker(code)
    analyze(client, song)
    jobs = wait_for(song["id"], "failed")
    assert all(message in job["error"] for job in jobs.values())
    assert list(settings.analysis_dir.iterdir()) == []
    use_worker(FAKE_OK)
    analyze(client, song)
    wait_for(song["id"], "done")


def test_cancel_stops_the_process(client, settings, add_song, use_worker, wait_for):
    use_worker("import time; time.sleep(60)")
    song = add_song()
    jobs = analyze(client, song)
    time.sleep(0.3)
    started = time.time()
    for job in jobs.values():
        assert client.post(f"/api/jobs/{job['id']}/cancel").json()["status"] == "cancelled"
    use_worker(FAKE_OK)
    analyze(client, song)
    wait_for(song["id"], "done")
    assert time.time() - started < 10
    assert len(list(settings.analysis_dir.iterdir())) == 2


def test_deleting_a_song_mid_analysis(client, settings, add_song, use_worker, wait_for):
    use_worker("import time; time.sleep(60)")
    song = add_song()
    analyze(client, song)
    time.sleep(0.3)
    assert client.delete(f"/api/songs/{song['id']}").status_code == 204
    use_worker(FAKE_OK)
    other = add_song(name="other.wav", samples=[0.1] * 44100)
    analyze(client, other)
    wait_for(other["id"], "done")


def test_jobs_interrupted_by_closing_the_app(client, settings, add_song, use_worker):
    use_worker("import time; time.sleep(60)")
    song = add_song()
    analyze(client, song, kinds=["beats"])
    with TestClient(create_app(settings), base_url="http://127.0.0.1") as restarted:
        [job] = restarted.get(f"/api/songs/{song['id']}/jobs").json()
        assert job["status"] == "failed" and "closed" in job["error"]


def test_wrong_model_for_the_job(client, add_song):
    song = add_song()
    body = {"kinds": ["beats"], "models": {"beats": DEFAULT_MODEL["chords"]}}
    assert client.post(f"/api/songs/{song['id']}/analyze", json=body).status_code == 422


def weights_file(tmp_path, url, content=b"weights"):
    import hashlib

    spec = MODELS[DEFAULT_MODEL["beats"]]
    digest = hashlib.sha256(content).hexdigest()
    return replace(spec, weights=replace(spec.weights, url=url, sha256=digest))


def test_weights_are_verified(tmp_path):
    def quiet(*_):
        pass

    source = tmp_path / "source.bin"
    source.write_bytes(b"weights")
    spec = weights_file(tmp_path, source.as_uri())
    folder = tmp_path / "w"
    folder.mkdir()
    with pytest.raises(WeightsError, match="not downloaded yet"):
        ensure_weights(spec, folder, True, quiet)
    path = ensure_weights(spec, folder, False, quiet)

    path.write_bytes(b"corrupt")
    with pytest.raises(WeightsError, match="damaged"):
        ensure_weights(spec, folder, True, quiet)
    assert ensure_weights(spec, folder, False, quiet).read_bytes() == b"weights"  # repaired

    path.unlink()
    source.write_bytes(b"tampered")
    with pytest.raises(WeightsError, match="does not match"):
        ensure_weights(spec, folder, False, quiet)
    missing = weights_file(tmp_path, (tmp_path / "gone").as_uri())
    with pytest.raises(WeightsError, match="could not be downloaded"):
        ensure_weights(missing, folder, False, quiet)
    assert list(folder.iterdir()) == []


def test_a_licence_to_accept_is_explained(tmp_path):
    with pytest.raises(WeightsError, match="Accept its licence at https://huggingface.co"):
        ensure_weights(MODELS["muscriptor-medium"], tmp_path, False, lambda *_: None)


def test_worker_command_is_the_real_one():
    assert jobs_module.WORKER[-1] == "rosace.analysis.worker"


def test_a_model_without_a_licence_is_never_offered(tmp_path):
    spec = MODELS["bs-roformer-sw"]
    settings = Settings(tmp_path / "data", tmp_path / "weights", offline=False)
    with TestClient(create_app(settings), base_url="http://127.0.0.1") as client:

        def offered() -> list[str]:
            return [m["id"] for m in client.get("/api/health").json()["models"]]

        assert spec.id not in offered() and DEFAULT_MODEL["stems"] in offered()
        with pytest.raises(WeightsError, match="licence is unknown"):
            ensure_weights(spec, settings.weights_dir, False, lambda *_: None)
        with (settings.weights_dir / spec.weights.filename).open("wb") as file:
            file.truncate(spec.weights.size_bytes)  # somebody who already has it keeps it
        assert spec.id in offered()
