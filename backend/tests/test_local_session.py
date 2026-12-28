from dataclasses import replace

import signals
from fastapi.testclient import TestClient

from rosace.local import LocalSession
from rosace.main import create_app


def test_each_launched_session_can_only_access_its_own_library(settings, tmp_path):
    other_settings = replace(settings, data_dir=tmp_path / "other")
    first = LocalSession(8321, settings.data_dir)
    second = LocalSession(8323, other_settings.data_dir)
    with (
        TestClient(
            create_app(settings, local_session=first), base_url="http://127.0.0.1:8321"
        ) as owner,
        TestClient(
            create_app(other_settings, local_session=second), base_url="http://127.0.0.1:8323"
        ) as other,
    ):
        own = {"Authorization": f"Bearer {first.token}"}
        foreign = {"Authorization": f"Bearer {second.token}"}
        path = signals.write(tmp_path / "tone.wav", signals.tone([220, 330], 3))
        added = owner.post(
            "/api/songs", headers=own, files={"file": ("tone.wav", path.read_bytes())}
        )
        assert added.status_code == 201
        song = added.json()["song"]
        url = f"/api/songs/{song['id']}"

        assert other.get("/api/songs", headers=foreign).json() == []
        assert owner.get("/api/songs").status_code == 403
        assert owner.get("/api/phone", headers=foreign).status_code == 403
        assert owner.delete(url, headers=foreign).status_code == 403
        assert owner.get(f"{url}/audio", params={"media": second.media}).status_code == 403
        assert owner.delete(url, params={"media": first.media}).status_code == 403
        heard = owner.get(
            f"{url}/audio", params={"media": first.media}, headers={"Range": "bytes=0-9"}
        )
        assert heard.status_code == 206
        assert heard.headers["cache-control"] == "no-store"
        assert (
            owner.delete(url, headers=own | {"Origin": "http://127.0.0.1:8323"}).status_code == 403
        )
        assert owner.get("/api/songs", headers=own).json() == [song]
