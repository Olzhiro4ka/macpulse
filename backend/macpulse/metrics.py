import json
import logging
import os
import platform
import plistlib
import pwd
import re
import stat
import subprocess
import threading
import time
from functools import lru_cache
from pathlib import Path
from typing import Protocol, TypedDict

import psutil

log = logging.getLogger(__name__)


class ProcessRow(TypedDict):
    pid: int
    ppid: int
    name: str
    cpu: float | None
    rss: int | None
    user: str | None
    create_time: float | None
    app: str
    bundle_id: str | None
    can_signal: bool


class Provider(Protocol):
    def collect(self) -> tuple[dict, list[ProcessRow]]: ...


def run_system_command(*args: str) -> bytes:
    return subprocess.run(args, check=True, capture_output=True, timeout=3).stdout


def protected_pids() -> set[int]:
    pid = os.getpid()
    protected = {0, 1, pid}
    try:
        protected.update(parent.pid for parent in psutil.Process(pid).parents())
    except psutil.Error:
        protected.add(os.getppid())
    return protected


def is_system_executable(path: str) -> bool:
    return path.startswith(
        ("/System/", "/bin/", "/usr/bin/", "/usr/libexec/", "/usr/sbin/", "/sbin/")
    )


def display_text(text: str) -> str:
    # Darwin process names can end with an incomplete UTF-8 sequence.
    return re.sub(r"[\ud800-\udfff]", "\ufffd", text)


@lru_cache(maxsize=4096)
def app_identity(executable: str) -> tuple[str | None, str | None]:
    bundle = next((p for p in Path(executable).parents if p.suffix.lower() == ".app"), None)
    if not bundle:
        return None, None
    try:
        path = bundle / "Contents" / "Info.plist"
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as file:
            maximum = 1_048_576
            metadata = os.fstat(file.fileno())
            if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > maximum:
                return bundle.stem, None
            encoded = file.read(maximum + 1)
            if len(encoded) > maximum:
                return bundle.stem, None
        info = plistlib.loads(encoded)
        if not isinstance(info, dict):
            return bundle.stem, None
        return str(info.get("CFBundleName") or bundle.stem), info.get("CFBundleIdentifier")
    except (OSError, ValueError, plistlib.InvalidFileException, TypeError):
        return bundle.stem, None


@lru_cache(maxsize=128)
def username(uid: int) -> str:
    try:
        return display_text(pwd.getpwuid(uid).pw_name)
    except KeyError:
        return str(uid)


def group_processes(rows: list[ProcessRow]) -> None:
    by_pid = {row["pid"]: row for row in rows}
    bundled = {row["pid"]: (row["app"], row["bundle_id"]) for row in rows if row["app"]}
    for row in rows:
        pid = row["pid"]
        visited: set[int] = set()
        while pid in by_pid and pid not in visited and pid not in bundled and pid > 1:
            visited.add(pid)
            pid = by_pid[pid]["ppid"]
        row["app"], row["bundle_id"] = bundled.get(pid, (row["name"], None))


def battery_details() -> dict:
    try:
        battery = psutil.sensors_battery()
    except (OSError, psutil.Error):
        battery = None
    data = {
        "percent": battery.percent if battery else None,
        "plugged": battery.power_plugged if battery else None,
        "seconds_left": battery.secsleft if battery and battery.secsleft >= 0 else None,
        "cycles": None,
        "capacity_percent": None,
    }
    try:
        entries = plistlib.loads(
            run_system_command("/usr/sbin/ioreg", "-a", "-r", "-c", "AppleSmartBattery")
        )
        if not entries:
            return data
        info = entries[0]
        data["cycles"] = info.get("CycleCount")
        maximum = info.get("AppleRawMaxCapacity")
        design = info.get("DesignCapacity")
        if isinstance(maximum, int) and isinstance(design, int) and design > 0 and maximum > 0:
            data["capacity_percent"] = round(100 * maximum / design, 1)
    except (OSError, ValueError, subprocess.SubprocessError, plistlib.InvalidFileException):
        log.debug("battery_capacity_unavailable")
    if data["seconds_left"] is None and battery:
        try:
            status = run_system_command("/usr/bin/pmset", "-g", "batt").decode(errors="replace")
            match = re.search(r"(\d+):(\d{2}) remaining", status)
            if match:
                data["seconds_left"] = 3600 * int(match[1]) + 60 * int(match[2])
        except (OSError, subprocess.SubprocessError):
            log.debug("battery_time_unavailable")
    return data


class NativeProvider:
    def __init__(self) -> None:
        version = platform.mac_ver()[0]
        if platform.machine() != "arm64" or not version or int(version.split(".")[0]) < 14:
            raise RuntimeError("Native monitoring requires macOS 14+ on Apple Silicon")
        self.network: tuple[float, int, int] | None = None
        self.battery: dict | None = None
        self.battery_at = 0.0
        self.process_cpu: dict[tuple[int, float], tuple[float, float]] = {}
        self.cpu_ready = False
        self.storage_path = "/System/Volumes/Data" if Path("/System/Volumes/Data").exists() else "/"

    def collect(self) -> tuple[dict, list[ProcessRow]]:
        now = time.monotonic()
        cpu = psutil.cpu_percent()
        cores = psutil.cpu_percent(percpu=True)
        memory = psutil.virtual_memory()
        swap = psutil.swap_memory()
        disk = psutil.disk_usage(self.storage_path)
        net = psutil.net_io_counters()
        rx = tx = None
        if net:
            if self.network:
                prev_at, prev_rx, prev_tx = self.network
                elapsed = max(now - prev_at, 0.001)
                rx = max(0, round((net.bytes_recv - prev_rx) / elapsed))
                tx = max(0, round((net.bytes_sent - prev_tx) / elapsed))
            self.network = (now, net.bytes_recv, net.bytes_sent)
        if self.battery is None or now - self.battery_at >= 30:
            self.battery = battery_details()
            self.battery_at = now
        system = {
            "cpu": cpu if self.cpu_ready else None,
            "cores": cores if self.cpu_ready else [],
            "ram_total": memory.total,
            "ram_used": memory.total - memory.available,
            "swap_total": swap.total,
            "swap_used": swap.used,
            "disk_total": disk.total,
            "disk_used": disk.used,
            "disk_free": disk.free,
            "net_rx": rx,
            "net_tx": tx,
            "battery": self.battery,
        }
        self.cpu_ready = True
        return system, self.collect_processes(now)

    def collect_processes(self, now: float) -> list[ProcessRow]:
        rows: list[ProcessRow] = []
        current_cpu = {}
        protected = protected_pids()
        uid = os.getuid()
        # Clear psutil's cached identities so a reused PID is read as a new process.
        psutil.process_iter.cache_clear()
        attributes = (
            "pid",
            "ppid",
            "name",
            "uids",
            "cpu_times",
            "memory_info",
            "create_time",
            "exe",
        )
        for process in psutil.process_iter(attributes, ad_value=None):
            data = process.info
            pid, created, times = data["pid"], data["create_time"], data["cpu_times"]
            cpu = None
            if created is not None and times is not None:
                key = (pid, created)
                value = times.user + times.system
                if key in self.process_cpu:
                    previous, previous_at = self.process_cpu[key]
                    cpu = round(100 * max(0, value - previous) / max(now - previous_at, 0.001), 1)
                current_cpu[key] = (value, now)
            app, bundle_id = app_identity(data["exe"]) if data["exe"] else (None, None)
            owner = data["uids"]
            rows.append(
                ProcessRow(
                    pid=pid,
                    ppid=data["ppid"] or 0,
                    name=display_text(data["name"] or f"PID {pid}"),
                    cpu=cpu,
                    rss=data["memory_info"].rss if data["memory_info"] else None,
                    user=username(owner.real) if owner is not None else None,
                    create_time=created,
                    app=display_text(app or ""),
                    bundle_id=display_text(bundle_id) if isinstance(bundle_id, str) else None,
                    can_signal=(
                        uid != 0
                        and owner is not None
                        and owner.real == owner.effective == uid
                        and created is not None
                        and pid not in protected
                        and bool(data["exe"])
                        and not is_system_executable(data["exe"])
                    ),
                )
            )
        self.process_cpu = current_cpu
        group_processes(rows)
        return rows


class DemoProvider:
    """Deterministic fixtures, selected only by explicit demo mode."""

    def collect(self) -> tuple[dict, list[ProcessRow]]:
        step = int(time.monotonic() / 2)
        cpu = (18, 30, 23, 36, 54, 46, 31, 24)[step % 8]
        gib = 1024**3
        system = {
            "cpu": cpu,
            "cores": [round(cpu * scale) for scale in (1.7, 1.4, 1.12, 0.88, 0.56, 0.34)],
            "ram_total": 16 * gib,
            "ram_used": 9 * gib,
            "swap_total": 2 * gib,
            "swap_used": gib // 2,
            "disk_total": 460 * gib,
            "disk_used": 285 * gib,
            "disk_free": 175 * gib,
            "net_rx": 754_000 + cpu * 7010,
            "net_tx": 110_000 + cpu * 1600,
            "battery": {
                "percent": 76,
                "plugged": False,
                "seconds_left": 12600,
                "cycles": 94,
                "capacity_percent": 96,
            },
        }
        apps = [
            ("Browser", "Browser", 0, 2.5),
            ("Browser Helper", "Browser", 100, 1.1),
            ("Editor", "Editor", 0, 0.72),
            ("Music", "Music", 0, 0.24),
            ("Terminal", "Terminal", 0, 0.12),
            ("Window Server", "Window Server", 0, 0.16),
        ]
        rows = [
            ProcessRow(
                pid=100 + index,
                ppid=ppid,
                name=name,
                cpu=round(cpu / (index + 2), 1),
                rss=int(memory * gib),
                user="demo",
                create_time=1_700_000_000 + index,
                app=app,
                bundle_id=f"demo.{app.lower().replace(' ', '-')}",
                can_signal=False,
            )
            for index, (name, app, ppid, memory) in enumerate(apps)
        ]
        return system, rows


class LiveCache:
    def __init__(self, mode: str) -> None:
        self.mode = mode
        self.payload: tuple[dict, str] | None = None
        self._stop = threading.Event()

    @property
    def snapshot(self) -> dict | None:
        return self.payload[0] if self.payload is not None else None

    def publish(self, system: dict, processes: list[ProcessRow]) -> dict:
        snapshot = {
            "captured_at": time.time(),
            "mode": self.mode,
            "system": system,
            "processes": processes,
        }
        self.payload = snapshot, json.dumps(snapshot, ensure_ascii=False, separators=(",", ":"))
        return snapshot

    def stop(self) -> None:
        self._stop.set()

    def wait(self, seconds: float) -> bool:
        return self._stop.wait(seconds)
