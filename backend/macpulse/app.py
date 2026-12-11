import asyncio
import logging
import secrets
import threading
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Path, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import Config
from .database import Database
from .metrics import DemoProvider, LiveCache, NativeProvider, Provider
from .processes import SignalRequest, send_signal
from .security import LocalOnly

log = logging.getLogger(__name__)


def collect_loop(cache: LiveCache, provider: Provider, database: Database) -> None:
    next_history = 0.0
    while True:
        started = time.monotonic()
        try:
            system, rows = provider.collect()
            snapshot = cache.publish(system, rows)
            if snapshot["system"]["cpu"] is not None and started >= next_history:
                database.record(snapshot)
                next_history = started + 30
        except Exception:
            log.exception("collector_failed")
        if cache.wait(max(0.1, 2 - (time.monotonic() - started))):
            return


def create_app(config: Config | None = None, provider: Provider | None = None) -> FastAPI:
    config = config or Config.from_env()
    token = secrets.token_urlsafe(32)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        source = provider or (NativeProvider() if config.mode == "native" else DemoProvider())
        database = Database(config.database)
        cache = LiveCache(config.mode)
        app.state.database = database
        app.state.cache = cache
        worker = threading.Thread(target=collect_loop, args=(cache, source, database), daemon=True)
        worker.start()
        log.info("collector_started mode=%s", config.mode)
        try:
            yield
        finally:
            cache.stop()
            await asyncio.to_thread(worker.join, 12)

    app = FastAPI(title="MacPulse", version="1.0.0", lifespan=lifespan)
    app.add_middleware(LocalOnly, config=config, token=token)

    @app.get("/health")
    def health():
        snapshot = app.state.cache.snapshot
        age = max(0, time.time() - snapshot["captured_at"]) if snapshot else None
        ready = age is not None and age < 7 and snapshot["system"]["cpu"] is not None
        return JSONResponse(
            {"status": "ready" if ready else "collecting", "mode": config.mode, "age": age},
            200 if ready else 503,
        )

    @app.get("/api/session")
    def session():
        return {"token": token, "mode": config.mode}

    @app.get("/api/live")
    def live():
        snapshot = app.state.cache.snapshot
        if snapshot is None:
            raise HTTPException(503, "Первый снимок ещё собирается")
        return snapshot

    @app.websocket("/ws")
    async def stream(socket: WebSocket):
        await socket.accept()
        last = None
        try:
            while True:
                snapshot = app.state.cache.snapshot
                if snapshot is not None and snapshot is not last:
                    await socket.send_json(snapshot)
                    last = snapshot
                try:
                    message = await asyncio.wait_for(socket.receive(), timeout=0.5)
                except TimeoutError:
                    continue
                if message["type"] == "websocket.disconnect":
                    return
                await socket.close(code=1008)
                return
        except WebSocketDisconnect:
            return

    @app.get("/api/history")
    def history(range: Literal["1h", "24h", "7d"] = "1h"):
        return app.state.database.history(range)

    @app.get("/api/history/{sample_id}/processes")
    def history_processes(sample_id: Annotated[int, Path(ge=1)]):
        rows = app.state.database.history_processes(sample_id)
        if rows is None:
            raise HTTPException(404, "Снимок не найден")
        return rows

    @app.post("/api/processes/{pid}/signal")
    def process_signal(pid: Annotated[int, Path(ge=1, le=2**31 - 1)], request: SignalRequest):
        send_signal(pid, request, config.mode)
        return {"status": "sent", "pid": pid, "signal": request.signal}

    if (config.frontend / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=config.frontend / "assets"), name="assets")

    @app.get("/", include_in_schema=False)
    def index():
        path = config.frontend / "index.html"
        if not path.is_file():
            raise HTTPException(503, "Сначала соберите интерфейс командой npm run build")
        return FileResponse(path)

    return app
