import os
import platform
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

Mode = Literal["native", "demo"]


@dataclass(frozen=True)
class Config:
    mode: Mode
    data_dir: Path
    port: int = 8765
    container: bool = False
    frontend: Path = Path(__file__).resolve().parents[2] / "frontend" / "dist"

    @property
    def database(self) -> Path:
        return self.data_dir / f"{self.mode}.sqlite3"

    @property
    def hosts(self) -> set[str]:
        names = {f"127.0.0.1:{self.port}", f"localhost:{self.port}"}
        if self.port == 80:
            names |= {"127.0.0.1", "localhost"}
        return names

    @classmethod
    def from_env(cls) -> "Config":
        mode = os.getenv("MACPULSE_MODE", "native")
        if mode not in {"native", "demo"}:
            raise ValueError("MACPULSE_MODE must be native or demo")
        container = os.getenv("MACPULSE_CONTAINER") == "1"
        if container and mode != "demo":
            raise ValueError("Container mode requires demo data")
        port = int(os.getenv("MACPULSE_PORT", "8765"))
        if not 1 <= port <= 65535:
            raise ValueError("Port must be between 1 and 65535")
        default_dir = (
            Path.home() / "Library" / "Application Support" / "MacPulse"
            if platform.system() == "Darwin"
            else Path.home() / ".local" / "share" / "macpulse"
        )
        return cls(
            mode, Path(os.getenv("MACPULSE_DATA_DIR", default_dir)).expanduser(), port, container
        )
