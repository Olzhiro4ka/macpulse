import os

import uvicorn

from .config import Config
from .telemetry import configure_logging


def main() -> None:
    os.umask(0o077)
    config = Config.from_env()
    configure_logging(config.data_dir, config.mode)
    uvicorn.run(
        "macpulse.app:create_app",
        factory=True,
        host="0.0.0.0" if config.container else "127.0.0.1",
        port=config.port,
        proxy_headers=False,
        access_log=False,
        log_config=None,
        ws_max_size=16_384,
        ws_max_queue=4,
    )


if __name__ == "__main__":
    main()
