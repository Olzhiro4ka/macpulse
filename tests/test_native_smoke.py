import io
import json
import runpy
import subprocess
from pathlib import Path
from unittest.mock import MagicMock


def test_native_smoke_waits_for_sqlite_after_live_readiness(monkeypatch):
    workflow = Path(__file__).resolve().parents[1] / "scripts" / "native-smoke.py"
    main = runpy.run_path(str(workflow))["main"]
    system = {"cpu": 20, "cores": [20], "ram_total": 1, "disk_total": 1}
    history = iter([[], [{"system": system}]])
    calls = []

    def request(url, timeout):
        assert timeout > 0
        calls.append(url.rsplit("/", 1)[-1])
        if url.endswith("/health"):
            data = {"mode": "native"}
        elif url.endswith("/api/live"):
            data = {"system": system}
        else:
            data = next(history)
        return io.BytesIO(json.dumps(data).encode())

    monkeypatch.setitem(main.__globals__, "urlopen", request)
    monkeypatch.setattr(subprocess, "Popen", MagicMock())
    main()
    assert calls.count("history?range=1h") == 2
