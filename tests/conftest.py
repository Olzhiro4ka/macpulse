import time

import pytest
from fastapi.testclient import TestClient
from macpulse.app import create_app
from macpulse.config import Config


@pytest.fixture
def client(tmp_path):
    with TestClient(
        create_app(Config("demo", tmp_path)),
        base_url="http://127.0.0.1:8765",
        client=("127.0.0.1", 50000),
    ) as connection:
        for _ in range(100):
            if connection.get("/health").status_code == 200:
                break
            time.sleep(0.01)
        assert connection.get("/health").status_code == 200
        yield connection


@pytest.fixture
def token(client):
    return {"X-MacPulse-Token": client.get("/api/session").json()["token"]}
