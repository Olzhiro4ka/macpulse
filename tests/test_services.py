import time
from pathlib import Path

import pytest
from macpulse.database import Database
from macpulse.metrics import DemoProvider
from macpulse.rules import RuleEngine
from macpulse.storage import Scan, open_root


def test_rule_duration_cooldown_and_missing_sample(tmp_path):
    db = Database(tmp_path / "demo.sqlite3")
    rules = RuleEngine(db)
    with db.connect() as conn:
        conn.execute("INSERT INTO rules(metric,threshold,duration,cooldown) VALUES ('cpu',50,4,10)")
    system, _ = DemoProvider().collect()
    system["cpu"] = 60
    for tick in (0, 2, 4, 6, 8, 10, 12, 14):
        rules.check({"captured_at": 100 + tick, "system": system}, tick)
    system["cpu"] = None
    rules.check({"captured_at": 116, "system": system}, 16)
    system["cpu"] = 70
    rules.check({"captured_at": 130, "system": system}, 30)
    rules.check({"captured_at": 132, "system": system}, 32)
    with db.connect() as conn:
        events = conn.execute("SELECT captured_at, value FROM events").fetchall()
    assert [tuple(row) for row in events] == [(104, 60), (114, 60)]


def test_scan_ignores_links_and_handles_cancel(tmp_path):
    root = tmp_path.resolve() / "scan"
    root.mkdir()
    content = tmp_path / "outside"
    content.mkdir()
    (content / "secret.txt").write_bytes(b"private")
    (root / "reference").symlink_to(content)
    (root / "file.pdf").write_bytes(b"abc")
    with pytest.raises(OSError):
        open_root(str(root / "reference"))
    with pytest.raises(OSError):
        open_root(str(root / "reference" / "nested"))
    job = Scan(str(root))
    job.run(open_root(str(root)))
    assert job.status()["categories"] == {"Документы": 3}
    assert job.status()["skipped_links"] == 1
    assert job.status()["largest"] == [{"path": "file.pdf", "bytes": 3}]
    job.cancel.set()
    job.run(open_root(str(root)))
    assert job.status()["status"] == "cancelled" and job.status()["files"] == 0


def test_demo_scan_and_settings_and_profile(client, token):
    denied = client.post("/api/scans", headers=token, json={"path": str(Path.home())})
    assert denied.status_code == 422
    scan = client.post("/api/scans", headers=token, json={"path": "/demo"})
    assert scan.status_code == 202
    for _ in range(50):
        result = client.get(f"/api/scans/{scan.json()['id']}").json()
        if result["status"] == "complete":
            break
        time.sleep(0.01)
    assert result["status"] == "complete"
    assert result["files"] == 3 and result["bytes"] > 0
    assert client.put("/api/settings", headers=token, json={"theme": "dark"}).status_code == 200
    assert client.get("/api/settings").json() == {"theme": "dark"}
    new = client.post(
        "/api/profiles", headers=token, json={"name": "Работа", "applications": ["Browser"]}
    )
    assert new.status_code == 201
    profile_id = new.json()["id"]
    preview = client.post(f"/api/profiles/{profile_id}/preview", headers=token).json()
    assert not preview["can_apply"]
    assert len(preview["targets"]) == 2
    rejected = client.post(
        "/api/profiles/apply", headers=token, json={"preview": preview["preview"], "confirm": True}
    )
    assert rejected.status_code == 403
    assert client.get("/api/battery/assertions").json()["available"] is False
