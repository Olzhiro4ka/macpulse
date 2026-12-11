import json
import logging
import time
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from threading import Lock

from starlette.types import ASGIApp, Receive, Scope, Send

BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.3, 0.5, 1, 2, 5)


class JsonLog(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if hasattr(record, "http"):
            data["http"] = record.http
        if record.exc_info:
            data["error_type"] = record.exc_info[0].__name__
        return json.dumps(data, ensure_ascii=False)


def configure_logging(directory: Path, mode: str) -> None:
    directory.mkdir(parents=True, mode=0o700, exist_ok=True)
    file_handler = RotatingFileHandler(
        directory / f"{mode}.log", maxBytes=1_048_576, backupCount=3, encoding="utf-8"
    )
    formatter = JsonLog()
    file_handler.setFormatter(formatter)
    console = logging.StreamHandler()
    console.setFormatter(formatter)
    logging.basicConfig(level=logging.INFO, handlers=[file_handler, console], force=True)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(name)
        logger.handlers.clear()
        logger.propagate = True


class ServiceStats:
    def __init__(self) -> None:
        self.lock = Lock()
        self.requests = 0
        self.client_errors = 0
        self.server_errors = 0
        self.total_seconds = 0.0
        self.buckets = [0] * len(BUCKETS)

    def observe(self, seconds: float, status: int) -> None:
        with self.lock:
            self.requests += 1
            self.client_errors += 400 <= status < 500
            self.server_errors += 500 <= status < 600
            self.total_seconds += seconds
            for index, threshold in enumerate(BUCKETS):
                self.buckets[index] += seconds <= threshold

    def render(self) -> str:
        with self.lock:
            lines = [
                "# TYPE macpulse_http_requests_total counter",
                f"macpulse_http_requests_total {self.requests}",
                "# TYPE macpulse_http_errors_total counter",
                f'macpulse_http_errors_total{{class="4xx"}} {self.client_errors}',
                f'macpulse_http_errors_total{{class="5xx"}} {self.server_errors}',
                "# TYPE macpulse_http_duration_seconds histogram",
            ]
            lines.extend(
                f'macpulse_http_duration_seconds_bucket{{le="{limit}"}} {count}'
                for limit, count in zip(BUCKETS, self.buckets, strict=True)
            )
            lines += [
                f'macpulse_http_duration_seconds_bucket{{le="+Inf"}} {self.requests}',
                f"macpulse_http_duration_seconds_sum {self.total_seconds:.9f}",
                f"macpulse_http_duration_seconds_count {self.requests}",
            ]
            return "\n".join(lines) + "\n"


class RequestStats:
    def __init__(self, app: ASGIApp, stats: ServiceStats) -> None:
        self.app = app
        self.stats = stats
        self.log = logging.getLogger(__name__)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = time.monotonic()
        status = 500

        async def record(response: dict) -> None:
            nonlocal status
            if response["type"] == "http.response.start":
                status = response["status"]
            await send(response)

        try:
            await self.app(scope, receive, record)
        finally:
            elapsed = time.monotonic() - started
            self.stats.observe(elapsed, status)
            if status >= 400 or scope["method"] not in {"GET", "HEAD", "OPTIONS"}:
                self.log.info(
                    "http_request",
                    extra={
                        "http": {
                            "method": scope["method"],
                            "status": status,
                            "ms": round(elapsed * 1000, 3),
                        }
                    },
                )
