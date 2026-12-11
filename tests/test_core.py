import os
import subprocess
import sys
import time

import psutil
import pytest
from fastapi import HTTPException
from macpulse.database import RETENTION, Database
from macpulse.metrics import DemoProvider, display_text, group_processes
from macpulse.processes import SignalRequest, send_signal
from starlette.websockets import WebSocketDisconnect


def test_history_top_twenty_and_retention(tmp_path):
    db = Database(tmp_path / "demo.sqlite3")
    now = time.time()
    system, processes = DemoProvider().collect()
    cohort = [dict(processes[0], pid=i, cpu=i, cmdline=["SECRET"]) for i in range(25)]
    db.record({"captured_at": now - RETENTION - 1, "system": system, "processes": cohort})
    db.record({"captured_at": now, "system": system, "processes": cohort})
    points = db.history("7d", now)
    assert len(points) == 1
    rows = db.history_processes(points[0]["id"])
    assert rows and len(rows) == 20
    assert [row["pid"] for row in rows] == list(range(24, 4, -1))
    assert all("cmdline" not in row for row in rows)
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM process_samples").fetchone()[0] == 20
        assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"


def test_grouping_parent_bundle_and_cycles():
    _, rows = DemoProvider().collect()
    parent, child = rows[:2]
    child["app"] = ""
    child["bundle_id"] = None
    group_processes([child, parent])
    assert child["app"] == parent["app"]
    assert child["bundle_id"] == parent["bundle_id"]
    child["app"] = ""
    parent["app"] = ""
    parent["ppid"] = child["pid"]
    group_processes([child, parent])
    assert child["app"] == child["name"] and parent["app"] == parent["name"]


def test_truncated_darwin_process_name_is_valid_unicode():
    assert display_text("Задача\udcd1") == "Задача\ufffd"
    assert display_text("Задача\udcd1").encode("utf-8")


def test_live_and_history_api(client):
    snapshot = client.get("/api/live").json()
    assert snapshot["system"]["cpu"] >= 0
    assert snapshot["mode"] == "demo"
    response = client.get("/api/history")
    assert response.status_code == 200 and response.json()
    sample = response.json()[0]["id"]
    assert len(client.get(f"/api/history/{sample}/processes").json()) > 0
    assert client.get("/api/history/5000/processes").status_code == 404
    assert client.get("/api/history?range=0").status_code == 422


def test_local_access_and_token(client, token):
    assert client.get("/api/live", headers={"Host": "foreign.example"}).status_code == 403
    assert client.get("/api/live", headers={"Origin": "http://evil.test"}).status_code == 403
    assert client.get("/api/session", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    target = "/api/processes/10/signal"
    payload = {"signal": "TERM", "confirm": "SIGTERM 10", "create_time": 5}
    response = client.post(target, json=payload)
    assert response.status_code == 403 and "токен" in response.json()["detail"]
    assert client.post(target, headers=token, json=payload).status_code == 403
    assert client.post(target.replace("10", "-1"), headers=token, json=payload).status_code == 422


def test_websocket_origin_and_payload(client):
    with pytest.raises(WebSocketDisconnect), client.websocket_connect("ws://127.0.0.1:8765/ws"):
        pass
    with client.websocket_connect(
        "ws://127.0.0.1:8765/ws", headers={"Origin": "http://127.0.0.1:8765"}
    ) as stream:
        first = stream.receive_json()
        assert first["mode"] == "demo"
        assert stream.receive_json()["captured_at"] > first["captured_at"]


def test_protected_processes():
    for pid in (1, os.getpid(), os.getppid()):
        request = SignalRequest(create_time=1, signal="TERM", confirm=f"SIGTERM {pid}")
        with pytest.raises(HTTPException) as error:
            send_signal(pid, request, "native")
        assert error.value.status_code == 403


@pytest.mark.skipif(os.getuid() == 0, reason="Native actions deliberately refuse root")
@pytest.mark.parametrize("kind", ["TERM", "KILL"])
def test_signal_only_dedicated_child(kind):
    with subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"]) as child:
        try:
            created = psutil.Process(child.pid).create_time()
            request = SignalRequest(
                create_time=created - 1, signal=kind, confirm=f"SIG{kind} {child.pid}"
            )
            with pytest.raises(HTTPException) as error:
                send_signal(child.pid, request, "native")
            assert error.value.status_code == 409 and child.poll() is None
            request.create_time = created
            send_signal(child.pid, request, "native")
            assert child.wait(timeout=5) in {-15, -9}
        finally:
            if child.poll() is None:
                child.kill()
