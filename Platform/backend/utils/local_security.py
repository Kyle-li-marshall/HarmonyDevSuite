"""Local-only security primitives for the single-machine SUITE backend.

This module is starlette-free so it can be unit-tested without httpx. The
HTTP middleware that uses these primitives lives in
`utils/local_security_middleware` and is only loaded by `main.py`.

Closes SEC-01 for the single-user local-tool model defined in ADR-0001.
"""
from __future__ import annotations

import os
import secrets
from pathlib import Path
from typing import Iterable


DEFAULT_ALLOWED_HOSTS = ("127.0.0.1", "localhost", "[::1]")
DEFAULT_ALLOWED_ORIGINS = (
    "http://127.0.0.1:21001",
    "http://localhost:21001",
)
TOKEN_HEADER = "X-Suite-Session"
_TOKEN_BYTES = 32
_TOKEN_LENGTH = _TOKEN_BYTES * 2  # hex-encoded

# Paths exempt from the token requirement: health check, session bootstrap,
# and SPA static assets (which are GET-only).
TOKEN_EXEMPT_PATHS: frozenset[str] = frozenset({
    "/api/health",
    "/api/session",
})

# HTTP methods that mutate state and require a token. WebSocket handshakes
# use GET but require a token because they upgrade to a long-lived channel.
TOKEN_REQUIRED_METHODS: frozenset[str] = frozenset({"POST", "PUT", "PATCH", "DELETE"})


class LocalSecurityConfig:
    """Configuration for the local security middleware."""

    def __init__(
        self,
        allowed_hosts: Iterable[str] = DEFAULT_ALLOWED_HOSTS,
        allowed_origins: Iterable[str] = DEFAULT_ALLOWED_ORIGINS,
        token_exempt_paths: Iterable[str] = TOKEN_EXEMPT_PATHS,
    ) -> None:
        self.allowed_hosts = frozenset(h.lower() for h in allowed_hosts)
        self.allowed_origins = frozenset(o.lower() for o in allowed_origins)
        self.token_exempt_paths = frozenset(token_exempt_paths)


class SessionTokenStore:
    """Persistent session token for the local single-user model.

    The token is generated once and stored at `path` (gitignored). On
    restart the same token is reused so existing browser sessions survive a
    backend restart. The file is created with `0600` permissions; if the
    file is ever exfiltrated the threat model assumes the local user is
    already compromised (ADR-0001).
    """

    def __init__(self, path: Path) -> None:
        self._path = path
        self._token: str | None = None

    def load_or_create(self) -> str:
        if self._token is not None:
            return self._token

        path = self._path
        if path.exists():
            token = path.read_text(encoding="utf-8").strip()
            if len(token) == _TOKEN_LENGTH and all(c in "0123456789abcdef" for c in token):
                self._token = token
                return token

        token = secrets.token_hex(_TOKEN_BYTES)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.write(fd, token.encode("utf-8"))
        finally:
            os.close(fd)
        os.chmod(str(path), 0o600)
        self._token = token
        return token

    @property
    def token(self) -> str:
        if self._token is None:
            raise RuntimeError("SessionTokenStore.load_or_create() not called")
        return self._token


def host_value(host_header: str) -> str:
    """Extract the host portion (no port) from a Host header value."""
    host = host_header or ""
    if host.startswith("["):
        if "]" in host:
            return host[: host.index("]") + 1].lower()
        return host.lower()
    if ":" in host:
        return host.rsplit(":", 1)[0].lower()
    return host.lower()


def origin_scheme_host(origin: str) -> str:
    """Normalise an Origin header to a comparable lower-case scheme://host[:port]."""
    return origin.rstrip("/").lower()


def is_origin_allowed(origin: str | None, config: LocalSecurityConfig) -> bool:
    """Return True if `origin` is allowed (or absent on a same-host GET).

    Browsers send `Origin` on cross-origin requests and on POST/PUT/DELETE.
    A missing Origin on a GET from a same-origin tab is normal and allowed.
    """
    if not origin:
        return True
    return origin_scheme_host(origin) in config.allowed_origins


def is_host_allowed(host: str, config: LocalSecurityConfig) -> bool:
    if not host:
        return False
    return host in config.allowed_hosts


def is_websocket_upgrade(connection_header: str, upgrade_header: str) -> bool:
    connection = (connection_header or "").lower()
    upgrade = (upgrade_header or "").lower()
    return "upgrade" in connection and upgrade == "websocket"


def path_exempt(path: str, config: LocalSecurityConfig) -> bool:
    """Return True if `path` does not require a session token.

    Static SPA assets (anything not under /api or /ws) are GET-only and
    served by StaticFiles; they are exempt. Health and session bootstrap
    endpoints are explicitly exempt.
    """
    if path in config.token_exempt_paths:
        return True
    if not path.startswith(("/api", "/ws")):
        return True
    return False


def requires_token(
    method: str,
    path: str,
    is_ws: bool,
    config: LocalSecurityConfig,
) -> bool:
    """Decide whether a request needs the session token.

    WebSocket upgrades always require a token (long-lived channel).
    State-changing methods require a token unless the path is exempt.
    """
    if is_ws:
        return True
    if method.upper() in TOKEN_REQUIRED_METHODS and not path_exempt(path, config):
        return True
    return False
