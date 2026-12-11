import json
import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

RETENTION = 7 * 86400
MAX_SAMPLES = RETENTION // 30 + 1
RANGES = {"1h": (3600, 30), "24h": (86400, 300), "7d": (RETENTION, 1800)}


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        path.touch(mode=0o600, exist_ok=True)
        path.chmod(0o600)
        with self.connect() as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("BEGIN IMMEDIATE")
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                # sqlite3.executescript would implicitly commit the migration lock.
                for statement in Path(__file__).with_name("001.sql").read_text().split(";"):
                    if statement.strip():
                        connection.execute(statement)
            elif version != 1:
                raise RuntimeError(f"Unsupported database version {version}")

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def record(self, snapshot: dict) -> None:
        timestamp = snapshot["captured_at"]
        system = snapshot["system"]
        top = sorted(snapshot["processes"], key=lambda row: row["cpu"] or 0, reverse=True)[:20]
        with self.connect() as conn:
            sample = conn.execute(
                "INSERT INTO system_samples(captured_at, payload) VALUES (?, ?)",
                (timestamp, json.dumps(system)),
            ).lastrowid
            conn.executemany(
                "INSERT INTO process_samples VALUES (?, ?, ?)",
                [
                    (sample, i, json.dumps({k: p[k] for k in ("pid", "name", "cpu", "rss", "app")}))
                    for i, p in enumerate(top, 1)
                ],
            )
            conn.execute(
                "DELETE FROM system_samples WHERE captured_at < ?", (timestamp - RETENTION,)
            )
            conn.execute(
                """DELETE FROM system_samples WHERE id IN (
                    SELECT id FROM system_samples ORDER BY captured_at DESC, id DESC
                    LIMIT -1 OFFSET ?
                )""",
                (MAX_SAMPLES,),
            )
            conn.execute("DELETE FROM events WHERE captured_at < ?", (timestamp - RETENTION,))

    def history(self, period: str, now: float | None = None) -> list[dict]:
        duration, step = RANGES[period]
        cutoff = (time.time() if now is None else now) - duration
        with self.connect() as conn:
            # Select the latest real sample in each time bucket.
            rows = conn.execute(
                """SELECT id, captured_at, payload FROM (
                    SELECT *, ROW_NUMBER() OVER (
                        PARTITION BY CAST(captured_at / ? AS INTEGER)
                        ORDER BY captured_at DESC, id DESC
                    ) AS bucket_rank FROM system_samples WHERE captured_at >= ?
                ) WHERE bucket_rank = 1 ORDER BY captured_at""",
                (step, cutoff),
            ).fetchall()
        return [
            {
                "id": row["id"],
                "captured_at": row["captured_at"],
                "system": json.loads(row["payload"]),
            }
            for row in rows
        ]

    def history_processes(self, sample_id: int) -> list[dict] | None:
        with self.connect() as conn:
            conn.execute("BEGIN")
            if not conn.execute(
                "SELECT id FROM system_samples WHERE id = ?", (sample_id,)
            ).fetchone():
                return None
            return [
                json.loads(row["payload"])
                for row in conn.execute(
                    "SELECT payload FROM process_samples WHERE sample_id = ? ORDER BY rank",
                    (sample_id,),
                )
            ]
