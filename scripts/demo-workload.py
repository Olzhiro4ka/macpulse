"""Run a short, controlled workload for the MacPulse demonstration."""

import os
import time

if __name__ == "__main__":
    print(f"Контрольный процесс PID {os.getpid()}", flush=True)
    end = time.monotonic() + 120
    while time.monotonic() < end:
        sum(range(600_000))
        time.sleep(0.01)
