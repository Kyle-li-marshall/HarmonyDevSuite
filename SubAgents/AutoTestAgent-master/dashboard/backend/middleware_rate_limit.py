"""
自定义速率限制中间件

使用 Python 标准库实现基于 IP 的滑动窗口限流，替代 slowapi 依赖。
支持全局默认限制和端点级别限制，超限返回 429 + 中文错误消息。
"""

import time
import json
from collections import defaultdict


# 全局默认限制：60次/分钟
DEFAULT_LIMIT = 60
DEFAULT_WINDOW = 60

# 端点级别限制配置：(method, path_pattern) -> (max_requests, window_seconds)
# 写操作使用更严格的限制，防止 API 滥用
ENDPOINT_LIMITS = {
    ("POST", "/api/tasks"): (10, 60),
    ("POST", "/api/tasks/*/cancel"): (20, 60),
    ("DELETE", "/api/tasks/batch"): (20, 60),
    ("POST", "/api/batch/plans"): (20, 60),
    ("POST", "/api/batch/execute"): (5, 60),
    ("DELETE", "/api/batch/plans/*"): (20, 60),
    ("POST", "/api/cases"): (20, 60),
    ("PUT", "/api/cases"): (20, 60),
    ("DELETE", "/api/cases/batch"): (20, 60),
    ("POST", "/api/cases/ai-parse"): (20, 60),
    ("POST", "/api/plans/resources"): (20, 60),
    ("DELETE", "/api/plans/resources/*"): (20, 60),
    ("PUT", "/api/plans/resources/*"): (20, 60),
    ("PUT", "/api/config/local"): (20, 60),
    ("POST", "/api/analyze"): (20, 60),
    ("POST", "/api/analyze-task"): (20, 60),
}

# 豁免路径（精确匹配）
EXEMPT_PATHS = {
    "/api/health",
    "/api/debug-logs",
}

# 豁免路径前缀（静态资源不受限）
EXEMPT_PREFIXES = (
    "/assets/",
    "/screenPath/",
    "/reports/",
)


def _match_path_pattern(pattern: str, path: str) -> bool:
    """检查请求路径是否匹配限流规则的模式（支持 * 通配符）"""
    if "*" not in pattern:
        return pattern == path
    parts = pattern.split("*")
    if len(parts) == 2:
        prefix, suffix = parts
        return path.startswith(prefix) and path.endswith(suffix)
    return False


class RateLimitMiddleware:
    """
    基于 IP 的滑动窗口速率限制中间件（纯 ASGI 实现）

    使用 defaultdict + time 标准库，按 IP 和端点维护请求时间戳列表。
    每次请求时清理过期记录，判断窗口内请求数是否超限。
    """

    def __init__(self, app):
        self.app = app
        # 存储结构：{(ip, method, path_pattern): [timestamp, ...]}
        self._requests = defaultdict(list)

    def _is_exempt(self, path: str) -> bool:
        """判断请求路径是否豁免限流（健康检查、调试日志、静态资源）"""
        if path in EXEMPT_PATHS:
            return True
        return any(path.startswith(prefix) for prefix in EXEMPT_PREFIXES)

    def _get_limit(self, method: str, path: str):
        """根据请求方法和路径匹配限流规则，返回 (max_requests, window_seconds) 或 None"""
        # 精确匹配优先
        key = (method, path)
        if key in ENDPOINT_LIMITS:
            return ENDPOINT_LIMITS[key]
        # 模式匹配（支持 * 通配符）
        for (m, pattern), limit in ENDPOINT_LIMITS.items():
            if m == method and _match_path_pattern(pattern, path):
                return limit
        return None

    def _is_rate_limited(self, ip: str, method: str, path: str) -> bool:
        """检查请求是否超过速率限制（滑动窗口算法）"""
        if self._is_exempt(path):
            return False

        limit = self._get_limit(method, path)
        if limit is None:
            max_requests, window = DEFAULT_LIMIT, DEFAULT_WINDOW
        else:
            max_requests, window = limit

        now = time.time()
        key = (ip, method, path)

        # 清理窗口外的过期记录
        cutoff = now - window
        self._requests[key] = [t for t in self._requests[key] if t > cutoff]

        if len(self._requests[key]) >= max_requests:
            return True

        self._requests[key].append(now)
        return False

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")

        # 豁免路径直接放行
        if self._is_exempt(path):
            await self.app(scope, receive, send)
            return

        # 提取客户端 IP
        client = scope.get("client")
        ip = client[0] if client else "unknown"
        method = scope.get("method", "GET")

        if self._is_rate_limited(ip, method, path):
            # 构造 429 响应（含中文错误消息）
            body = json.dumps(
                {"detail": "请求过于频繁，请稍后再试"}, ensure_ascii=False
            ).encode("utf-8")
            await send(
                {
                    "type": "http.response.start",
                    "status": 429,
                    "headers": [
                        (b"content-type", b"application/json; charset=utf-8"),
                        (b"content-length", str(len(body)).encode()),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": body})
            return

        await self.app(scope, receive, send)
