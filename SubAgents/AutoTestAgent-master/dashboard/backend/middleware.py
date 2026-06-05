import time
import logging

from starlette.requests import Request
from starlette.responses import Response

from logger import request_id_var, generate_request_id

_logger = logging.getLogger("webui.access")

SKIP_PATHS = {"/favicon.ico"}
STATIC_PREFIXES = ("/assets/", "/screenPath/", "/reports/")


class RequestLoggingMiddleware:
    """纯 ASGI 中间件，避免 BaseHTTPMiddleware 对 SSE 流式响应的干扰"""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        if scope["type"] == "websocket":
            await self.app(scope, receive, send)
            return

        # HTTP 请求
        headers = dict(scope.get("headers", []))
        rid = headers.get(b"x-request-id", b"").decode() or generate_request_id()
        request_id_var.set(rid)

        path = scope.get("path", "")
        if path in SKIP_PATHS:
            await self.app(scope, receive, send)
            return

        is_static = any(path.startswith(p) for p in STATIC_PREFIXES)
        method = scope.get("method", "")
        client = scope.get("client")
        client_host = client[0] if client else "-"
        start = time.perf_counter()

        if not is_static:
            _logger.info(f"[{rid}] → {method} {path} from {client_host}")

        # 拦截响应以记录日志和注入 request-id header
        response_status = None
        sent_headers = False

        async def send_with_logging(message):
            if message["type"] == "http.response.start":
                response_status = message.get("status", 0)
                # 注入 X-Request-ID header
                headers_list = list(message.get("headers", []))
                headers_list.append((b"x-request-id", rid.encode()))
                message["headers"] = headers_list
                sent_headers = True
            await send(message)

        try:
            await self.app(scope, receive, send_with_logging)
            duration = (time.perf_counter() - start) * 1000
            status = response_status or 0

            if is_static:
                _logger.debug(f"[{rid}] ← {method} {path} {status} {duration:.1f}ms")
            else:
                _logger.info(f"[{rid}] ← {method} {path} {status} {duration:.1f}ms")

        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            _logger.error(f"[{rid}] ✗ {method} {path} 500 {duration:.1f}ms - {e}")
            raise
