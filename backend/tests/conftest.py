from __future__ import annotations

import time
from pathlib import Path

import pytest
import signals
from fastapi.testclient import TestClient

from guitar_ai.config import PROJECT_ROOT, Settings
from guitar_ai.main import create_app


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(tmp_path / "data", PROJECT_ROOT / "weights", offline=True)


@pytest.fixture
def client(settings: Settings):
    with TestClient(create_app(settings), base_url="http://127.0.0.1") as client:
        yield client


@pytest.fixture
def add_song(client: TestClient, tmp_path: Path):
    def add(samples=None, name: str = "tone.wav", rate: int = signals.RATE) -> dict:
        samples = signals.tone([220, 330], 3) if samples is None else samples
        path = signals.write(tmp_path / name, samples, rate)
        response = client.post("/api/songs", files={"file": (name, path.read_bytes())})
        assert response.status_code == 201, response.text
        return response.json()["song"]

    return add


@pytest.fixture
def wait_for(client: TestClient):
    def wait(song_id: str, *statuses: str, timeout: float = 40) -> dict[str, dict]:
        deadline = time.time() + timeout
        while time.time() < deadline:
            jobs = {j["kind"]: j for j in client.get(f"/api/songs/{song_id}/jobs").json()}
            if jobs and all(j["status"] in statuses for j in jobs.values()):
                return jobs
            time.sleep(0.05)
        raise AssertionError(f"Timed out: {jobs}")

    return wait
