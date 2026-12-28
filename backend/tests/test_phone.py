"""The door for iPhones: closed unless opened, and then only for reading, with a token."""

import socket
import sqlite3

import httpx
import pytest
from fastapi.testclient import TestClient

from rosace import phone
from rosace.db import SCHEMA_VERSION, Database
from rosace.main import create_app
from rosace.phone import CODE_ATTEMPTS, CODE_SECONDS, READABLE, PairingCode, is_home_address

SONG_PARTS = ["", "/beats", "/chords", "/peaks", "/audio", "/stems", "/stems/guitar/audio"]


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@pytest.fixture
def access(client):
    access = client.app.state.phone
    access.port = free_port()
    access.find_address = lambda: "127.0.0.1"  # tests stay on this Mac
    return access


def switch(client, on: bool) -> dict:
    response = client.put("/api/phone", json={"on": on})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def door(client, access):
    """What a phone would talk to, on a real port."""
    switch(client, True)
    with httpx.Client(base_url=f"http://127.0.0.1:{access.port}") as door:
        yield door


def pair(client, door, name="My phone") -> dict:
    code = client.post("/api/phone/code").json()["code"]
    answer = door.post("/api/pair", json={"code": code, "name": name})
    assert answer.status_code == 200, answer.text
    return {"Authorization": f"Bearer {answer.json()['token']}"}


def test_it_is_off_until_the_owner_turns_it_on_and_after_a_restart(client, settings, access):
    status = client.get("/api/phone").json()
    assert (status["on"], status["code"], status["link"], status["address"]) == (False,) + (
        None,
    ) * 3
    with pytest.raises(httpx.ConnectError):
        httpx.get(f"http://127.0.0.1:{access.port}/api/songs")
    assert client.post("/api/phone/code").status_code == 409

    assert switch(client, True)["on"]
    assert httpx.get(f"http://127.0.0.1:{access.port}/api/songs").status_code == 401
    assert not switch(client, False)["on"]
    with pytest.raises(httpx.ConnectError):
        httpx.get(f"http://127.0.0.1:{access.port}/api/songs")

    switch(client, True)
    with TestClient(create_app(settings), base_url="http://127.0.0.1") as restarted:
        assert restarted.get("/api/phone").json()["on"] is False


def test_a_paired_phone_reads_songs_and_can_play_parts_of_them(client, door, add_song):
    song = add_song()
    known = pair(client, door)
    [found] = door.get("/api/songs", headers=known).json()
    assert (found["id"], found["title"]) == (song["id"], "tone")
    assert not {"original_filename", "source_url"} & set(found)
    assert door.get(f"/api/songs/{song['id']}", headers=known).json() == found
    assert door.get(f"/api/songs/{song['id']}/chords?level=beginner", headers=known).json() is None

    whole = client.get(f"/api/songs/{song['id']}/audio").content
    path = f"/api/songs/{song['id']}/audio"
    assert door.get(path, headers=known).content == whole
    part = door.get(path, headers=known | {"Range": "bytes=10-19"})
    assert (part.status_code, part.content) == (206, whole[10:20])
    [listed] = client.get("/api/phone").json()["phones"]
    assert listed["name"] == "My phone" and listed["last_seen_at"]


def test_every_readable_address_needs_the_right_token(client, door, add_song):
    song = add_song()
    pair(client, door)
    paths = ["/api/songs", *(f"/api/songs/{song['id']}{part}" for part in SONG_PARTS)]
    assert len(paths) == len(READABLE)
    wrong = [
        {},
        {"Authorization": "Bearer wrong"},
        {"Authorization": "Bearer"},
        {"Authorization": "x"},
    ]
    for path in paths:
        for headers in wrong:
            assert door.get(path, headers=headers).status_code == 401, (path, headers)
        assert door.get(f"{path}?token=wrong").status_code == 401


def test_nothing_else_exists_behind_the_door(client, door, add_song):
    song = add_song()
    known = pair(client, door)
    allowed = {("GET", path) for path in READABLE} | {("POST", "/api/pair")}
    main = client.app.openapi()["paths"]
    tried = 0
    for path, methods in main.items():
        for method in (*map(str.upper, methods), "HEAD", "OPTIONS"):
            if (method, path) in allowed:
                continue
            real = path.replace("{song_id}", song["id"]).replace("{name}", "guitar")
            answer = door.request(method, real, headers=known)
            assert answer.status_code == 404, (method, path)
            tried += 1
    assert tried > 40
    for path in [
        "/",
        "/docs",
        "/redoc",
        "/openapi.json",
        "/index.html",
        "/api/songs/",
        "/api/pair",
    ]:
        assert door.get(path, headers=known).status_code == 404, path
    assert door.get(f"/api/songs/{song['id']}/stems/evil/audio", headers=known).status_code == 404
    assert door.get("/api/songs/unknown/audio", headers=known).status_code == 404
    assert client.get(f"/api/songs/{song['id']}").status_code in (404, 405)  # and nothing new here


def test_web_pages_are_refused_even_with_a_token(client, door):
    known = pair(client, door)
    for origin in ["https://evil.example", "http://localhost:8321", "null"]:
        assert door.get("/api/songs", headers=known | {"Origin": origin}).status_code == 404


def test_a_code_works_once(client, door):
    code = client.get("/api/phone").json()["code"]
    assert door.post("/api/pair", json={"code": code}).status_code == 200
    assert door.post("/api/pair", json={"code": code}).status_code == 403
    assert client.get("/api/phone").json()["code"] is None


def test_a_code_dies_after_a_handful_of_wrong_attempts(client, door):
    code = client.get("/api/phone").json()["code"]
    wrong = f"{(int(code) + 1) % 10**8:08}"
    for _ in range(CODE_ATTEMPTS):
        assert door.post("/api/pair", json={"code": wrong}).status_code == 403
    assert door.post("/api/pair", json={"code": code}).status_code == 403
    assert client.get("/api/phone").json()["phones"] == []


def test_a_code_expires():
    now = [1000.0]
    code = PairingCode(lambda: now[0])
    assert not code.redeem("")  # there is none yet
    code.renew()
    shown, seconds = code.shown()
    assert seconds == CODE_SECONDS and len(shown) == 8
    now[0] += CODE_SECONDS
    assert code.shown() is None and not code.redeem(shown)


def test_strange_pairing_requests_are_refused(client, door):
    assert door.post("/api/pair", content=b"x" * 5000).status_code == 413
    for body in (b"", b"[]", b'{"code": 5}', b'{"name": "x"}', b"\xff\xfe"):
        assert door.post("/api/pair", content=body).status_code == 422
    assert client.get("/api/phone").json()["code"]  # none of them was an attempt


def test_a_removed_phone_is_locked_out(client, door):
    first, second = pair(client, door, "First"), pair(client, door, "Second")
    phones = client.get("/api/phone").json()["phones"]
    gone = next(p["id"] for p in phones if p["name"] == "First")
    left = client.delete(f"/api/phone/paired/{gone}").json()["phones"]
    assert [p["name"] for p in left] == ["Second"]
    assert door.get("/api/songs", headers=first).status_code == 401
    assert door.get("/api/songs", headers=second).status_code == 200
    assert client.delete(f"/api/phone/paired/{gone}").status_code == 404


def test_neither_token_nor_code_is_stored_or_logged(client, door, settings, caplog, capfd):
    code = client.post("/api/phone/code").json()["code"]
    token = door.post("/api/pair", json={"code": code, "name": "a"}).json()["token"]
    door.get("/api/songs", headers={"Authorization": f"Bearer {token}"})
    door.get("/api/songs", headers={"Authorization": f"Bearer {token}x"})
    written = b"".join(p.read_bytes() for p in settings.data_dir.glob("rosace.db*"))
    assert token.encode() not in written and code.encode() not in written
    output = caplog.text + "".join(capfd.readouterr())
    assert token not in output and code not in output


def test_the_main_server_still_answers_this_mac_only(client, door):
    known = pair(client, door)
    for host in ["192.168.1.20:8321", "my-mac.local:8321", "evil.example"]:
        for path in ["/api/songs", "/api/phone"]:
            assert client.get(path, headers=known | {"Host": host}).status_code == 403
    refused = client.put(
        "/api/phone", json={"on": True}, headers={"Origin": "https://evil.example"}
    )
    assert refused.status_code == 403
    assert client.get("/api/pair").status_code == 404


def test_main_listens_on_this_mac_only(monkeypatch, settings):
    from rosace import main

    asked = {}

    def run(server, sockets):
        asked["address"] = sockets[0].getsockname()
        asked["app"] = server.config.app

    monkeypatch.setattr(main.Settings, "from_env", lambda: settings)
    monkeypatch.setattr(main.os, "umask", lambda _: None)
    monkeypatch.setattr(main.uvicorn.Server, "run", run)
    monkeypatch.setattr("sys.argv", ["rosace", "--port", "0", "--no-open"])
    main.main()
    host, port = asked["address"]
    assert host == "127.0.0.1"
    assert asked["app"].state.phone.port == port + 1


def test_only_home_addresses_are_used(client, access):
    home = ["192.168.1.20", "10.0.0.5", "172.20.10.2"]
    other = ["8.8.8.8", "100.64.0.1", "169.254.1.1", "127.0.0.1", "172.32.0.1", "", "::1"]
    assert [is_home_address(a) for a in home + other] == [True] * 3 + [False] * 7
    access.find_address = lambda: None
    answer = client.put("/api/phone", json={"on": True})
    assert answer.status_code == 409 and "Wi-Fi" in answer.json()["detail"]


def test_another_network_closes_the_door(client, access, monkeypatch):
    monkeypatch.setattr(phone, "WATCH_SECONDS", 0.02)
    switch(client, True)
    access.find_address = lambda: "192.168.7.7"
    for _ in range(200):
        status = client.get("/api/phone").json()
        if not status["on"]:
            break
    assert "changed networks" in status["message"]
    with pytest.raises(httpx.ConnectError):
        httpx.get(f"http://127.0.0.1:{access.port}/api/songs")


def test_a_port_in_use_is_explained(client, access):
    with socket.socket() as other:
        other.bind(("127.0.0.1", access.port))
        other.listen()
        answer = client.put("/api/phone", json={"on": True})
    assert answer.status_code == 409 and "another program" in answer.json()["detail"]


def test_a_library_from_before_iphones_still_opens(tmp_path):
    path = tmp_path / "old.db"
    Database(path)
    with sqlite3.connect(path) as db:
        db.execute("DROP TABLE phones")
        db.execute("PRAGMA user_version = 6")
    with Database(path).connect() as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        assert db.execute("SELECT count(*) FROM phones").fetchone()[0] == 0
