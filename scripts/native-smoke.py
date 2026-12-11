"""Exercise the native provider via the real loopback server without exporting local data."""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen


def main():
    backend = str(Path(__file__).resolve().parents[1] / "backend")
    with tempfile.TemporaryDirectory() as test_dir:
        env = dict(
            os.environ,
            PYTHONPATH=backend,
            MACPULSE_MODE="native",
            MACPULSE_PORT="18761",
            MACPULSE_DATA_DIR=test_dir,
            MACPULSE_CONTAINER="0",
        )
        with subprocess.Popen([sys.executable, "-m", "macpulse"], env=env) as server:
            try:
                base = "http://127.0.0.1:18761"
                deadline = time.monotonic() + 15
                while True:
                    try:
                        with urlopen(f"{base}/health", timeout=2) as response:
                            assert json.load(response)["mode"] == "native"
                        break
                    except URLError:
                        if time.monotonic() >= deadline or server.poll() is not None:
                            raise
                        time.sleep(0.25)
                for path in ("/api/live", "/api/history?range=1h"):
                    with urlopen(base + path, timeout=3) as response:
                        data = json.load(response)
                    assert data
                    system = (data[-1] if isinstance(data, list) else data)["system"]
                    assert 0 <= system["cpu"] <= 100
                    assert system["cores"] and system["ram_total"] > 0
                    assert system["disk_total"] > 0
                print("Native smoke: real CPU, cores, RAM, disk and history returned")
            finally:
                server.terminate()
                server.wait(timeout=15)


if __name__ == "__main__":
    main()
