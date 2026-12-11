import json
import os
import subprocess
import sys
import time

import psutil
import pytest
from fastapi.testclient import TestClient
from macpulse.app import create_app
from macpulse.config import Config
from macpulse.metrics import DemoProvider


def test_settings_persist_after_restart(tmp_path):
    config = Config("demo", tmp_path)
    for expected in ("system", "dark"):
        with TestClient(
            create_app(config), base_url="http://127.0.0.1:8765", client=("127.0.0.1", 50000)
        ) as client:
            assert client.get("/api/settings").json() == {"theme": expected}
            token = client.get("/api/session").json()["token"]
            assert (
                client.put(
                    "/api/settings", headers={"X-MacPulse-Token": token}, json={"theme": "dark"}
                ).status_code
                == 200
            )


def test_nonloopback_rejected(tmp_path):
    with TestClient(
        create_app(Config("demo", tmp_path)),
        base_url="http://127.0.0.1:8765",
        client=("192.0.2.10", 50000),
    ) as client:
        assert client.get("/health").status_code == 403
        assert client.get("/api/session").status_code == 403


@pytest.mark.skipif(os.getuid() == 0, reason="Native actions deliberately refuse root")
def test_native_profile_only_signals_confirmed_dedicated_child(tmp_path):
    with subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"]) as child:
        try:
            created = psutil.Process(child.pid).create_time()

            class ControlledProvider:
                def collect(self):
                    system, rows = DemoProvider().collect()
                    row = dict(
                        rows[0],
                        pid=child.pid,
                        create_time=created,
                        app="MacPulse acceptance child",
                        can_signal=True,
                    )
                    return system, [row]

            app = create_app(Config("native", tmp_path), provider=ControlledProvider())
            with TestClient(
                app, base_url="http://127.0.0.1:8765", client=("127.0.0.1", 50000)
            ) as client:
                for _ in range(50):
                    if client.get("/health").status_code == 200:
                        break
                    time.sleep(0.01)
                credentials = {"X-MacPulse-Token": client.get("/api/session").json()["token"]}
                config = {"name": "Проверка", "applications": ["MacPulse acceptance child"]}
                profile_id = client.post("/api/profiles", headers=credentials, json=config).json()[
                    "id"
                ]
                response = client.post(f"/api/profiles/{profile_id}/preview", headers=credentials)
                assert [row["pid"] for row in response.json()["targets"]] == [child.pid]
                chosen = {"preview": response.json()["preview"], "confirm": False}
                path = "/api/profiles/apply"
                assert client.post(path, headers=credentials, json=chosen).status_code == 422
                assert child.poll() is None
                chosen["confirm"] = True
                sent = client.post(path, headers=credentials, json=chosen)
                assert json.loads(sent.content) == [{"pid": child.pid, "sent": True}]
                assert child.wait(timeout=5) == -15
                assert client.post(path, headers=credentials, json=chosen).status_code == 409
        finally:
            if child.poll() is None:
                child.kill()
