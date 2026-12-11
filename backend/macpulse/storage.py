import heapq
import os
import stat
import threading
import time
import uuid
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from fastapi import HTTPException

FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
MAX_ENTRIES = 100_000
MAX_DEPTH = 64
MAX_SECONDS = 45
EXTENSIONS = {
    "Изображения": {".png", ".jpg", ".jpeg", ".gif", ".heic", ".webp", ".svg", ".tiff"},
    "Видео": {".mp4", ".mov", ".mkv", ".avi", ".m4v"},
    "Аудио": {".wav", ".mp3", ".aac", ".flac", ".m4a"},
    "Документы": {".pdf", ".docx", ".txt", ".md", ".xlsx", ".csv", ".pages", ".key"},
    "Архивы": {".zip", ".tar", ".gz", ".xz", ".7z", ".dmg"},
}


def open_root(path: str) -> int:
    if not path.startswith("/") or ".." in path.split("/"):
        raise ValueError("Укажите абсолютный путь к папке без '..'")
    fd = os.open("/", FLAGS)
    try:
        for component in Path(path).parts[1:]:
            next_fd = os.open(component, FLAGS, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        return fd
    except BaseException:
        os.close(fd)
        raise


@dataclass
class Scan:
    path: str
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    cancel: threading.Event = field(default_factory=threading.Event)
    lock: threading.Lock = field(default_factory=threading.Lock)
    result: dict = field(
        default_factory=lambda: {
            "status": "running",
            "entries": 0,
            "files": 0,
            "bytes": 0,
            "errors": 0,
            "skipped_links": 0,
            "depth_limited": 0,
            "largest": [],
            "categories": {},
        }
    )

    def status(self) -> dict:
        with self.lock:
            data = self.result.copy()
        if self.cancel.is_set() and data["status"] == "running":
            data["status"] = "cancelling"
        return {"id": self.id, "path": self.path, **data}

    def run(self, fd: int) -> None:
        counts: Counter = Counter()
        categories: Counter = Counter()
        largest: list[tuple[int, str]] = []
        started = time.monotonic()

        def stopped() -> bool:
            return (
                self.cancel.is_set()
                or counts["entries"] >= MAX_ENTRIES
                or time.monotonic() - started >= MAX_SECONDS
            )

        def publish(status: str) -> None:
            with self.lock:
                self.result = {
                    "status": status,
                    **{
                        key: counts[key]
                        for key in (
                            "entries",
                            "files",
                            "bytes",
                            "errors",
                            "skipped_links",
                            "depth_limited",
                        )
                    },
                    "largest": [
                        {"bytes": n, "path": name} for n, name in sorted(largest, reverse=True)
                    ],
                    "categories": dict(categories.most_common()),
                }

        def walk(directory: int, relative: Path, depth: int) -> None:
            try:
                with os.scandir(directory) as entries:
                    for entry in entries:
                        if stopped():
                            return
                        counts["entries"] += 1
                        if counts["entries"] % 128 == 0:
                            publish("running")
                        child = relative / entry.name
                        try:
                            info = entry.stat(follow_symlinks=False)
                            if stat.S_ISLNK(info.st_mode):
                                counts["skipped_links"] += 1
                            elif stat.S_ISDIR(info.st_mode):
                                if depth >= MAX_DEPTH:
                                    counts["depth_limited"] += 1
                                    continue
                                child_fd = os.open(entry.name, FLAGS, dir_fd=directory)
                                try:
                                    walk(child_fd, child, depth + 1)
                                finally:
                                    os.close(child_fd)
                            elif stat.S_ISREG(info.st_mode):
                                size = info.st_size
                                counts["files"] += 1
                                counts["bytes"] += size
                                extension = child.suffix.casefold()
                                category = next(
                                    (
                                        name
                                        for name, suffixes in EXTENSIONS.items()
                                        if extension in suffixes
                                    ),
                                    "Прочее",
                                )
                                categories[category] += size
                                item = (size, str(child).encode("utf-8", "replace").decode())
                                if len(largest) < 40:
                                    heapq.heappush(largest, item)
                                else:
                                    heapq.heappushpop(largest, item)
                        except OSError:
                            counts["errors"] += 1
            except OSError:
                counts["errors"] += 1

        try:
            walk(fd, Path(), 0)
            status = (
                "cancelled"
                if self.cancel.is_set()
                else (
                    "partial"
                    if stopped() or counts["depth_limited"] or counts["errors"]
                    else "complete"
                )
            )
            publish(status)
        finally:
            os.close(fd)


class Scans:
    def __init__(self, demo_folder: Path | None) -> None:
        self.demo_folder = demo_folder
        self.jobs: dict[str, Scan] = {}
        self.lock = threading.Lock()

    def start(self, path: str) -> dict:
        try:
            if self.demo_folder is not None:
                if path != "/demo":
                    raise HTTPException(422, "В демо доступна учебная папка /demo")
                real_path = str(self.demo_folder.resolve())
            else:
                real_path = path
            with self.lock:
                if any(
                    job.status()["status"] in {"running", "cancelling"}
                    for job in self.jobs.values()
                ):
                    raise HTTPException(409, "Сначала дождитесь или отмените текущее сканирование")
                fd = open_root(real_path)
                job = Scan(path)
                self.jobs[job.id] = job
                if len(self.jobs) > 8:
                    del self.jobs[next(iter(self.jobs))]
                try:
                    threading.Thread(target=job.run, args=(fd,), daemon=True).start()
                except RuntimeError:
                    os.close(fd)
                    del self.jobs[job.id]
                    raise
            return job.status()
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except PermissionError as error:
            raise HTTPException(403, "macOS не разрешила читать эту папку") from error
        except OSError as error:
            raise HTTPException(
                422, "Папка не найдена или путь содержит символическую ссылку"
            ) from error

    def get(self, job_id: str) -> Scan:
        with self.lock:
            job = self.jobs.get(job_id)
        if job is None:
            raise HTTPException(404, "Сканирование не найдено")
        return job

    def cancel_all(self) -> None:
        with self.lock:
            for job in self.jobs.values():
                job.cancel.set()
