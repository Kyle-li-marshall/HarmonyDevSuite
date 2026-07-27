"""Regression tests for the local security primitives (SEC-01).

Pure-function tests live here and do NOT require starlette/httpx. Middleware
integration tests live separately and are skipped when httpx is unavailable
(matches the existing 3 backend import errors documented in §2.3 of the
engineering assessment).
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from utils.local_security import (
    DEFAULT_ALLOWED_HOSTS,
    DEFAULT_ALLOWED_ORIGINS,
    TOKEN_HEADER,
    TOKEN_REQUIRED_METHODS,
    LocalSecurityConfig,
    SessionTokenStore,
    host_value,
    is_host_allowed,
    is_origin_allowed,
    is_websocket_upgrade,
    path_exempt,
    requires_token,
)


def _has_httpx() -> bool:
    try:
        import httpx  # noqa: F401
        import starlette.testclient  # noqa: F401
        return True
    except ImportError:
        return False


_HAS_HTTPX = _has_httpx()


class TestSessionTokenStore(unittest.TestCase):
    def test_creates_new_token(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".session_token"
            store = SessionTokenStore(path)
            token = store.load_or_create()
            self.assertEqual(len(token), 64)
            self.assertTrue(path.exists())
            self.assertEqual(path.read_text(encoding="utf-8"), token)

    def test_reuses_existing_token(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".session_token"
            existing = "a" * 64
            path.write_text(existing, encoding="utf-8")
            store = SessionTokenStore(path)
            token = store.load_or_create()
            self.assertEqual(token, existing)

    def test_regenerates_on_corrupt_token_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".session_token"
            path.write_text("garbage-not-hex", encoding="utf-8")
            store = SessionTokenStore(path)
            token = store.load_or_create()
            self.assertEqual(len(token), 64)
            self.assertNotEqual(token, "garbage-not-hex")

    def test_regenerates_on_wrong_length(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".session_token"
            path.write_text("a" * 32, encoding="utf-8")
            store = SessionTokenStore(path)
            token = store.load_or_create()
            self.assertEqual(len(token), 64)
            self.assertNotEqual(token, "a" * 32)

    def test_token_property_raises_before_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = SessionTokenStore(Path(tmp) / "x")
            with self.assertRaises(RuntimeError):
                _ = store.token

    def test_creates_parent_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested" / "dir" / ".session_token"
            store = SessionTokenStore(path)
            store.load_or_create()
            self.assertTrue(path.exists())

    def test_token_is_hex_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = SessionTokenStore(Path(tmp) / ".session_token")
            token = store.load_or_create()
            self.assertTrue(all(c in "0123456789abcdef" for c in token))


class TestHostParsing(unittest.TestCase):
    def test_ipv4_with_port(self):
        self.assertEqual(host_value("127.0.0.1:21002"), "127.0.0.1")

    def test_ipv4_no_port(self):
        self.assertEqual(host_value("127.0.0.1"), "127.0.0.1")

    def test_localhost_with_port(self):
        self.assertEqual(host_value("localhost:21002"), "localhost")

    def test_ipv6_bracketed_with_port(self):
        self.assertEqual(host_value("[::1]:21002"), "[::1]")

    def test_empty_host(self):
        self.assertEqual(host_value(""), "")

    def test_external_host_not_allowed(self):
        config = LocalSecurityConfig()
        self.assertFalse(is_host_allowed("example.com", config))

    def test_loopback_host_allowed(self):
        config = LocalSecurityConfig()
        for h in DEFAULT_ALLOWED_HOSTS:
            self.assertTrue(is_host_allowed(h, config), f"expected {h} allowed")

    def test_empty_host_not_allowed(self):
        config = LocalSecurityConfig()
        self.assertFalse(is_host_allowed("", config))


class TestOriginEnforcement(unittest.TestCase):
    def test_missing_origin_allowed(self):
        config = LocalSecurityConfig()
        self.assertTrue(is_origin_allowed(None, config))
        self.assertTrue(is_origin_allowed("", config))

    def test_allowed_origin(self):
        config = LocalSecurityConfig()
        for o in DEFAULT_ALLOWED_ORIGINS:
            self.assertTrue(is_origin_allowed(o, config), f"expected {o} allowed")

    def test_malicious_origin_rejected(self):
        config = LocalSecurityConfig()
        self.assertFalse(is_origin_allowed("https://example.invalid", config))
        self.assertFalse(is_origin_allowed("http://10.0.0.1:21001", config))

    def test_origin_normalised_case_insensitive(self):
        config = LocalSecurityConfig()
        self.assertTrue(is_origin_allowed("HTTP://127.0.0.1:21001", config))

    def test_origin_trailing_slash_normalised(self):
        config = LocalSecurityConfig()
        self.assertTrue(is_origin_allowed("http://127.0.0.1:21001/", config))


class TestPathExemption(unittest.TestCase):
    def test_health_exempt(self):
        config = LocalSecurityConfig()
        self.assertTrue(path_exempt("/api/health", config))

    def test_session_exempt(self):
        config = LocalSecurityConfig()
        self.assertTrue(path_exempt("/api/session", config))

    def test_static_asset_exempt(self):
        config = LocalSecurityConfig()
        self.assertTrue(path_exempt("/", config))
        self.assertTrue(path_exempt("/index.html", config))
        self.assertTrue(path_exempt("/assets/main.js", config))

    def test_api_write_not_exempt(self):
        config = LocalSecurityConfig()
        self.assertFalse(path_exempt("/api/skills", config))
        self.assertFalse(path_exempt("/api/config", config))

    def test_websocket_path_not_exempt(self):
        config = LocalSecurityConfig()
        self.assertFalse(path_exempt("/ws/tasks", config))


class TestWebSocketUpgrade(unittest.TestCase):
    def test_detects_websocket(self):
        self.assertTrue(is_websocket_upgrade("Upgrade", "websocket"))

    def test_rejects_non_websocket(self):
        self.assertFalse(is_websocket_upgrade("keep-alive", ""))

    def test_case_insensitive(self):
        self.assertTrue(is_websocket_upgrade("upgrade", "WebSocket"))

    def test_missing_upgrade_header(self):
        self.assertFalse(is_websocket_upgrade("upgrade", ""))


class TestRequiresToken(unittest.TestCase):
    def test_websocket_always_requires_token(self):
        config = LocalSecurityConfig()
        self.assertTrue(requires_token("GET", "/ws/tasks", True, config))
        self.assertTrue(requires_token("GET", "/api/health", True, config))

    def test_write_methods_require_token(self):
        config = LocalSecurityConfig()
        for method in TOKEN_REQUIRED_METHODS:
            self.assertTrue(
                requires_token(method, "/api/skills", False, config),
                f"expected {method} to require token",
            )

    def test_get_does_not_require_token(self):
        config = LocalSecurityConfig()
        self.assertFalse(requires_token("GET", "/api/skills", False, config))

    def test_health_exempt_from_token_even_for_post(self):
        # /api/health is exempt regardless of method (HealthCheck protocol).
        config = LocalSecurityConfig()
        self.assertFalse(requires_token("POST", "/api/health", False, config))

    def test_session_endpoint_exempt(self):
        config = LocalSecurityConfig()
        self.assertFalse(requires_token("POST", "/api/session", False, config))

    def test_static_exempt_from_token(self):
        config = LocalSecurityConfig()
        self.assertFalse(requires_token("GET", "/assets/main.js", False, config))
        self.assertFalse(requires_token("POST", "/index.html", False, config))


@unittest.skipUnless(_HAS_HTTPX, "httpx/starlette TestClient not available")
class TestMiddlewareIntegration(unittest.TestCase):
    """End-to-end tests through the LocalSecurityMiddleware.

    Requires httpx + starlette.testclient — the same dependency gap noted in
    §2.3 of the engineering assessment. Skipped until step 4 installs the
    dev group.
    """

    def _build_app(self) -> tuple:
        from fastapi import FastAPI
        from starlette.testclient import TestClient
        from utils.local_security_middleware import LocalSecurityMiddleware

        with tempfile.TemporaryDirectory() as tmp:
            token_path = Path(tmp) / ".session_token"
            store = SessionTokenStore(token_path)
            store.load_or_create()
            config = LocalSecurityConfig()
            app = FastAPI()
            app.add_middleware(LocalSecurityMiddleware, config=config, token_store=store)

            @app.get("/api/health")
            async def health():
                return {"status": "ok"}

            @app.get("/api/session")
            async def session():
                return {"token": store.token}

            @app.put("/api/config")
            async def update_config():
                return {"ok": True}

            @app.get("/api/skills")
            async def list_skills():
                return {"skills": []}

            return app, store, TestClient(app)

    def test_health_accessible_without_token(self):
        app, store, client = self._build_app()
        r = client.get("http://127.0.0.1:21002/api/health", headers={"host": "127.0.0.1:21002"})
        self.assertEqual(r.status_code, 200)

    def test_session_endpoint_returns_token(self):
        app, store, client = self._build_app()
        r = client.get("http://127.0.0.1:21002/api/session", headers={"host": "127.0.0.1:21002"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["token"], store.token)

    def test_write_without_token_rejected(self):
        app, store, client = self._build_app()
        r = client.put(
            "http://127.0.0.1:21002/api/config",
            headers={"host": "127.0.0.1:21002"},
            json={},
        )
        self.assertEqual(r.status_code, 401)

    def test_write_with_valid_token_accepted(self):
        app, store, client = self._build_app()
        r = client.put(
            "http://127.0.0.1:21002/api/config",
            headers={TOKEN_HEADER: store.token, "host": "127.0.0.1:21002"},
            json={},
        )
        self.assertEqual(r.status_code, 200)

    def test_write_with_wrong_token_rejected(self):
        app, store, client = self._build_app()
        r = client.put(
            "http://127.0.0.1:21002/api/config",
            headers={TOKEN_HEADER: "deadbeef", "host": "127.0.0.1:21002"},
            json={},
        )
        self.assertEqual(r.status_code, 401)

    def test_malicious_origin_rejected(self):
        app, store, client = self._build_app()
        r = client.get(
            "http://127.0.0.1:21002/api/health",
            headers={"host": "127.0.0.1:21002", "origin": "https://example.invalid"},
        )
        self.assertEqual(r.status_code, 403)

    def test_external_host_rejected(self):
        app, store, client = self._build_app()
        r = client.get(
            "http://127.0.0.1:21002/api/health",
            headers={"host": "example.com:21002"},
        )
        self.assertEqual(r.status_code, 403)

    def test_get_skills_without_token_accepted(self):
        app, store, client = self._build_app()
        r = client.get(
            "http://127.0.0.1:21002/api/skills",
            headers={"host": "127.0.0.1:21002"},
        )
        self.assertEqual(r.status_code, 200)


if __name__ == "__main__":
    unittest.main()
