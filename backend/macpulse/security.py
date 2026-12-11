import hmac
from ipaddress import ip_address

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from .config import Config


class LocalOnly:
    def __init__(self, app: ASGIApp, config: Config, token: str) -> None:
        self.app = app
        self.config = config
        self.token = token

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in {"http", "websocket"}:
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        hosts = headers.getlist("host")
        host = hosts[0].lower() if len(hosts) == 1 else ""
        origins = headers.getlist("origin")
        peer = scope.get("client")
        loopback = bool(peer and ip_address(peer[0]).is_loopback)
        valid_origin = origins == [f"http://{host}"]
        websocket = scope["type"] == "websocket"
        local = (
            (loopback or self.config.container)
            and host in self.config.hosts
            and (valid_origin or (not origins and not websocket))
            and headers.get("sec-fetch-site") not in {"cross-site", "same-site"}
        )
        if websocket:
            if not local:
                await send({"type": "websocket.close", "code": 1008})
                return
            await self.app(scope, receive, send)
            return
        altering = scope["method"] not in {"GET", "HEAD", "OPTIONS"}
        supplied = headers.get("x-macpulse-token", "").encode()
        if not local or (altering and not hmac.compare_digest(supplied, self.token.encode())):
            response = JSONResponse({"detail": "Локальный доступ или токен не подтверждён"}, 403)
            await response(scope, receive, send)
            return

        async def send_with_headers(message: dict) -> None:
            if message["type"] == "http.response.start":
                message.setdefault("headers", []).extend(
                    [
                        (b"cache-control", b"no-store"),
                        (b"x-content-type-options", b"nosniff"),
                        (b"x-frame-options", b"DENY"),
                        (b"referrer-policy", b"no-referrer"),
                    ]
                )
            await send(message)

        await self.app(scope, receive, send_with_headers)
