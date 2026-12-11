import asyncio
import json
import logging
import secrets
import sqlite3
import subprocess
import threading
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Path, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import Config
from .database import Database
from .metrics import DemoProvider, LiveCache, NativeProvider, Provider, run_system_command
from .processes import SignalRequest, send_signal
from .profiles import Profile, ProfileActions, ProfileApply
from .rules import Rule, RuleEngine
from .security import LocalOnly
from .storage import Scans
from .telemetry import RequestStats, ServiceStats

log = logging.getLogger(__name__)


class ScanRequest(BaseModel):
    path: str = Field(min_length=1, max_length=1024)


class Settings(BaseModel):
    theme: Literal["light", "dark", "system"]


def collect_loop(
    cache: LiveCache, provider: Provider, database: Database, rules: RuleEngine
) -> None:
    next_history = 0.0
    while True:
        started = time.monotonic()
        try:
            system, rows = provider.collect()
            snapshot = cache.publish(system, rows)
            rules.check(snapshot)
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
        demo_folder = None
        if config.mode == "demo":
            demo_folder = config.data_dir / "demo-files"
            demo_folder.mkdir(exist_ok=True, mode=0o700)
            for name, size in (
                ("Учебное видео.mov", 6_000_000),
                ("Отчёт.pdf", 18_000),
                ("Архив.zip", 250_000),
            ):
                # Demo fixtures are sparse files in the demo data directory.
                file = demo_folder / name
                if not file.exists():
                    with file.open("xb") as stream:
                        stream.truncate(size)
        app.state.scans = Scans(demo_folder)
        app.state.profiles = ProfileActions()
        rules = RuleEngine(database)
        worker = threading.Thread(
            target=collect_loop, args=(cache, source, database, rules), daemon=True
        )
        worker.start()
        log.info("collector_started mode=%s", config.mode)
        try:
            yield
        finally:
            cache.stop()
            app.state.scans.cancel_all()
            await asyncio.to_thread(worker.join, 12)

    app = FastAPI(title="MacPulse", version="1.0.0", lifespan=lifespan)
    app.add_middleware(LocalOnly, config=config, token=token)
    stats = ServiceStats()
    app.add_middleware(RequestStats, stats=stats)

    @app.get("/metrics", response_class=PlainTextResponse)
    def service_metrics():
        return stats.render()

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
        payload = app.state.cache.payload
        if payload is None:
            raise HTTPException(503, "Первый снимок ещё собирается")
        return Response(payload[1], media_type="application/json")

    @app.websocket("/ws")
    async def stream(socket: WebSocket):
        await socket.accept()
        last = None
        try:
            while True:
                payload = app.state.cache.payload
                if payload is not None and payload is not last:
                    await socket.send_text(payload[1])
                    last = payload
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
    def history_processes(sample_id: Annotated[int, Path(ge=1, le=2**63 - 1)]):
        rows = app.state.database.history_processes(sample_id)
        if rows is None:
            raise HTTPException(404, "Снимок не найден")
        return rows

    @app.post("/api/processes/{pid}/signal")
    def process_signal(pid: Annotated[int, Path(ge=1, le=2**31 - 1)], request: SignalRequest):
        send_signal(pid, request, config.mode)
        return {"status": "sent", "pid": pid, "signal": request.signal}

    @app.get("/api/battery/assertions")
    def assertions():
        if config.mode == "demo":
            return {"available": False, "text": "Диагностика сна доступна в нативном режиме"}
        try:
            stdout = run_system_command("/usr/bin/pmset", "-g", "assertions")
        except (OSError, subprocess.SubprocessError) as error:
            raise HTTPException(503, "macOS не предоставила сведения о сне") from error
        return {"available": True, "text": stdout[:65536].decode(errors="replace")}

    @app.post("/api/scans", status_code=202)
    def start_scan(request: ScanRequest):
        return app.state.scans.start(request.path)

    @app.get("/api/scans/{job_id}")
    def scan_status(job_id: Annotated[str, Path(pattern=r"^[a-f0-9]{32}$")]):
        return app.state.scans.get(job_id).status()

    @app.delete("/api/scans/{job_id}")
    def scan_cancel(job_id: Annotated[str, Path(pattern=r"^[a-f0-9]{32}$")]):
        job = app.state.scans.get(job_id)
        job.cancel.set()
        return job.status()

    @app.get("/api/rules")
    def list_rules():
        with app.state.database.connect() as conn:
            return [dict(row) for row in conn.execute("SELECT * FROM rules ORDER BY id")]

    @app.post("/api/rules", status_code=201)
    def add_rule(rule: Rule):
        with app.state.database.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if conn.execute("SELECT COUNT(*) FROM rules").fetchone()[0] >= 100:
                raise HTTPException(409, "Разрешено не больше 100 правил")
            rule_id = conn.execute(
                "INSERT INTO rules(metric,threshold,duration,cooldown) VALUES (?,?,?,?)",
                (rule.metric, rule.threshold, rule.duration, rule.cooldown),
            ).lastrowid
        return {"id": rule_id, **rule.model_dump()}

    @app.delete("/api/rules/{rule_id}")
    def delete_rule(rule_id: Annotated[int, Path(ge=1, le=2**63 - 1)]):
        with app.state.database.connect() as conn:
            if not conn.execute("DELETE FROM rules WHERE id=?", (rule_id,)).rowcount:
                raise HTTPException(404, "Правило не найдено")
        return {"deleted": rule_id}

    @app.get("/api/events")
    def events():
        with app.state.database.connect() as conn:
            return [
                dict(row) for row in conn.execute("SELECT * FROM events ORDER BY id DESC LIMIT 100")
            ]

    @app.get("/api/settings")
    def get_settings():
        with app.state.database.connect() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key='theme'").fetchone()
        return {"theme": row["value"] if row else "system"}

    @app.put("/api/settings")
    def set_settings(settings: Settings):
        with app.state.database.connect() as conn:
            conn.execute(
                """INSERT INTO settings(key,value) VALUES ('theme',?)
                   ON CONFLICT(key) DO UPDATE SET value=excluded.value""",
                (settings.theme,),
            )
        return settings

    @app.get("/api/profiles")
    def list_profiles():
        with app.state.database.connect() as conn:
            return [
                {
                    "id": row["id"],
                    "name": row["name"],
                    "applications": json.loads(row["applications"]),
                }
                for row in conn.execute("SELECT * FROM profiles ORDER BY id")
            ]

    @app.post("/api/profiles", status_code=201)
    def add_profile(profile: Profile):
        with app.state.database.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if conn.execute("SELECT COUNT(*) FROM profiles").fetchone()[0] >= 50:
                raise HTTPException(409, "Разрешено не больше 50 профилей")
            try:
                profile_id = conn.execute(
                    "INSERT INTO profiles(name,applications) VALUES (?,?)",
                    (profile.name, json.dumps(profile.applications)),
                ).lastrowid
            except sqlite3.IntegrityError as error:
                raise HTTPException(409, "Имя профиля уже используется") from error
        return {"id": profile_id, **profile.model_dump()}

    @app.delete("/api/profiles/{profile_id}")
    def delete_profile(profile_id: Annotated[int, Path(ge=1, le=2**63 - 1)]):
        with app.state.database.connect() as conn:
            if not conn.execute("DELETE FROM profiles WHERE id=?", (profile_id,)).rowcount:
                raise HTTPException(404, "Профиль не найден")
        app.state.profiles.discard(profile_id)
        return {"deleted": profile_id}

    @app.post("/api/profiles/{profile_id}/preview")
    def preview_profile(profile_id: Annotated[int, Path(ge=1, le=2**63 - 1)]):
        with app.state.database.connect() as conn:
            row = conn.execute(
                "SELECT applications FROM profiles WHERE id=?", (profile_id,)
            ).fetchone()
        if row is None:
            raise HTTPException(404, "Профиль не найден")
        return app.state.profiles.preview(
            profile_id, json.loads(row["applications"]), app.state.cache.snapshot
        )

    @app.post("/api/profiles/apply")
    def apply_profile(request: ProfileApply):
        return app.state.profiles.apply(request, config.mode)

    if (config.frontend / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=config.frontend / "assets"), name="assets")

    @app.get("/", include_in_schema=False)
    def index():
        path = config.frontend / "index.html"
        if not path.is_file():
            raise HTTPException(503, "Сначала соберите интерфейс командой npm run build")
        return FileResponse(path)

    return app
