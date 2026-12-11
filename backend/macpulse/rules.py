import time
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from .database import Database

Metric = Literal["cpu", "swap_mib", "battery", "disk_gib"]


class Rule(BaseModel):
    metric: Metric
    threshold: float = Field(ge=0, le=1_000_000, allow_inf_nan=False)
    duration: int = Field(ge=2, le=86_400)
    cooldown: int = Field(ge=2, le=604_800)

    @model_validator(mode="after")
    def percent_range(self) -> "Rule":
        if self.metric in {"cpu", "battery"} and self.threshold > 100:
            raise ValueError("Порог для процентов должен быть от 0 до 100")
        return self


def reading(system: dict, metric: str) -> float | None:
    if metric == "cpu":
        return system["cpu"]
    if metric == "swap_mib":
        return system["swap_used"] / 2**20
    if metric == "battery":
        return system["battery"]["percent"]
    return system["disk_free"] / 2**30


class RuleEngine:
    def __init__(self, database: Database) -> None:
        self.database = database
        self.exceeded_since: dict[int, float] = {}
        self.last_check: float | None = None

    def check(self, snapshot: dict, monotonic: float | None = None) -> None:
        now = time.monotonic() if monotonic is None else monotonic
        if self.last_check is not None and now - self.last_check > 6:
            self.exceeded_since.clear()
        self.last_check = now
        timestamp = snapshot["captured_at"]
        with self.database.connect() as conn:
            rules = conn.execute("SELECT * FROM rules").fetchall()
            active = {rule["id"] for rule in rules}
            self.exceeded_since = {
                key: value for key, value in self.exceeded_since.items() if key in active
            }
            for rule in rules:
                key, metric = rule["id"], rule["metric"]
                value = reading(snapshot["system"], metric)
                limit = rule["threshold"]
                exceeds = value is not None and (
                    value <= limit if metric in {"battery", "disk_gib"} else value >= limit
                )
                if not exceeds:
                    self.exceeded_since.pop(key, None)
                    continue
                since = self.exceeded_since.setdefault(key, now)
                if now - since < rule["duration"]:
                    continue
                # Conditional update also handles removal or competing writes after SELECT.
                updated = conn.execute(
                    """UPDATE rules SET last_triggered = ? WHERE id = ?
                       AND (last_triggered IS NULL OR last_triggered <= ?)""",
                    (timestamp, key, timestamp - rule["cooldown"]),
                )
                if updated.rowcount:
                    conn.execute(
                        "INSERT INTO events(rule_id,captured_at,metric,value) VALUES (?,?,?,?)",
                        (key, timestamp, metric, value),
                    )
                    conn.execute(
                        """DELETE FROM events WHERE id IN (
                            SELECT id FROM events ORDER BY id DESC LIMIT -1 OFFSET 10000
                        )"""
                    )
