import os
import signal
from typing import Literal

import psutil
from fastapi import HTTPException
from pydantic import BaseModel, Field

from .metrics import is_system_executable, protected_pids


class SignalRequest(BaseModel):
    create_time: float = Field(ge=0, allow_inf_nan=False)
    signal: Literal["TERM", "KILL"]
    confirm: str


def send_signal(pid: int, request: SignalRequest, mode: str) -> None:
    if mode != "native":
        raise HTTPException(403, "Управление процессами недоступно в демо")
    if request.confirm != f"SIG{request.signal} {pid}":
        raise HTTPException(422, "Подтвердите выбранный сигнал и PID")
    uid = os.getuid()
    if uid == 0 or pid < 2 or pid in protected_pids():
        raise HTTPException(403, "Процесс защищён")
    try:
        process = psutil.Process(pid)
        owner = process.uids()
        if owner.real != uid or owner.effective != uid:
            raise HTTPException(403, "Процесс принадлежит другому пользователю")
        executable = process.exe()
        if not executable or is_system_executable(executable):
            raise HTTPException(403, "Системный процесс или недоступный путь")
        if process.create_time() != request.create_time:
            raise HTTPException(409, "PID уже относится к другому процессу")
        process.send_signal(signal.SIGTERM if request.signal == "TERM" else signal.SIGKILL)
    except psutil.NoSuchProcess as error:
        raise HTTPException(404, "Процесс уже завершился") from error
    except psutil.AccessDenied as error:
        raise HTTPException(403, "macOS запретила действие") from error
