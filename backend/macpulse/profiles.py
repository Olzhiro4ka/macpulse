import threading
import time
from dataclasses import dataclass
from secrets import token_urlsafe
from typing import Annotated

from fastapi import HTTPException
from pydantic import BaseModel, Field, StringConstraints, field_validator

from .metrics import ProcessRow
from .processes import SignalRequest, send_signal

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)]


class Profile(BaseModel):
    name: Name
    applications: list[Name] = Field(min_length=1, max_length=40)

    @field_validator("applications")
    @classmethod
    def unique_apps(cls, apps: list[str]) -> list[str]:
        return list(dict.fromkeys(apps))


class ProfileApply(BaseModel):
    preview: str = Field(min_length=16, max_length=128)
    confirm: bool


@dataclass
class Preview:
    id: int
    expires: float
    targets: list[ProcessRow]


class ProfileActions:
    def __init__(self) -> None:
        self.previews: dict[str, Preview] = {}
        self.lock = threading.Lock()

    def preview(self, profile_id: int, names: list[str], snapshot: dict | None) -> dict:
        if not snapshot or time.time() - snapshot["captured_at"] > 6:
            raise HTTPException(503, "Дождитесь свежего списка процессов")
        folded = {name.casefold() for name in names}
        targets = [
            row
            for row in snapshot["processes"]
            if folded.intersection({row["app"].casefold(), (row["bundle_id"] or "").casefold()})
        ]
        can_signal = [row for row in targets if row["can_signal"]]
        if len(can_signal) > 100:
            raise HTTPException(422, "Профиль выбрал более 100 процессов. Сократите список.")
        key = token_urlsafe(24)
        with self.lock:
            now = time.monotonic()
            self.previews = {k: v for k, v in self.previews.items() if v.expires > now}
            if len(self.previews) >= 32:
                del self.previews[next(iter(self.previews))]
            self.previews[key] = Preview(profile_id, now + 90, can_signal)
        return {"preview": key, "targets": targets, "can_apply": bool(can_signal)}

    def discard(self, profile_id: int) -> None:
        with self.lock:
            self.previews = {k: v for k, v in self.previews.items() if v.id != profile_id}

    def apply(self, request: ProfileApply, mode: str) -> list[dict]:
        if mode != "native":
            raise HTTPException(403, "Закрытие приложений недоступно в демо")
        if not request.confirm:
            raise HTTPException(422, "Подтвердите закрытие приложений")
        with self.lock:
            preview = self.previews.pop(request.preview, None)
        if preview is None or preview.expires < time.monotonic():
            raise HTTPException(409, "Предпросмотр устарел. Повторите выбор.")
        results = []
        for row in preview.targets:
            pid = row["pid"]
            request = SignalRequest(
                create_time=row["create_time"], signal="TERM", confirm=f"SIGTERM {pid}"
            )
            try:
                send_signal(pid, request, mode)
                results.append({"pid": pid, "sent": True})
            except HTTPException as error:
                results.append({"pid": pid, "sent": False, "detail": error.detail})
        return results
