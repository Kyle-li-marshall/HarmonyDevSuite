"""Starlette middleware that wraps the local-security primitives.

Imported only by `main.py` after FastAPI is available. Tests of the pure
logic live in `tests/test_local_security.py` against
`utils.local_security` directly and do not need this module.
"""
from __future__ import annotations

import secrets

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from utils.local_security import (
    TOKEN_HEADER,
    LocalSecurityConfig,
    SessionTokenStore,
    host_value,
    is_host_allowed,
    is_origin_allowed,
    is_websocket_upgrade,
    requires_token,
)


class LocalSecurityMiddleware(BaseHTTPMiddleware):
    """Enforces loopback Host/Origin + session token for state-changing ops.

    Order of checks per request:
    1. Host must be loopback (or in allow-list).
    2. Origin (if present) must be loopback/frontend allow-list.
    3. If the path/method requires a token, the `X-Suite-Session` header
       must equal the configured session token.
    4. WebSocket handshakes always require a token.

    Read-only GETs on health/session/static are exempt.
    """

    def __init__(self, app, config: LocalSecurityConfig, token_store: SessionTokenStore) -> None:
        super().__init__(app)
        self._config = config
        self._token_store = token_store

    async def dispatch(self, request: Request, call_next):
        host = host_value(request.headers.get("host", ""))
        if not is_host_allowed(host, self._config):
            return JSONResponse(
                status_code=403,
                content={"detail": f"Host {host!r} not allowed"},
            )

        origin = request.headers.get("origin")
        if not is_origin_allowed(origin, self._config):
            return JSONResponse(
                status_code=403,
                content={"detail": "Origin not allowed"},
            )

        path = request.url.path
        method = request.method.upper()
        is_ws = is_websocket_upgrade(
            request.headers.get("connection", ""),
            request.headers.get("upgrade", ""),
        )
        if requires_token(method, path, is_ws, self._config):
            supplied = request.headers.get(TOKEN_HEADER, "")
            expected = self._token_store.token
            if not supplied or not secrets.compare_digest(supplied, expected):
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Missing or invalid session token"},
                )

        return await call_next(request)
