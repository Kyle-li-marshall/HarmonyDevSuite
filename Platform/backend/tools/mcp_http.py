"""Validate local IDE MCP endpoints using a real protocol handshake."""
from __future__ import annotations

import asyncio
import ipaddress
from datetime import timedelta
from typing import Literal
from urllib.parse import urlsplit

import httpx
from mcp import ClientSession, McpError
from mcp.client.sse import sse_client
from mcp.client.streamable_http import streamable_http_client

RemoteMcpTransport = Literal["sse", "streamable-http"]


def validate_local_mcp_endpoint(endpoint: str) -> None:
    try:
        url = urlsplit(endpoint)
        host = url.hostname or ""
        _ = url.port
    except ValueError as exc:
        raise ValueError("MCP 地址无效") from exc
    if url.scheme not in {"http", "https"} or not host:
        raise ValueError("MCP 地址必须是本机 HTTP 或 HTTPS 地址")
    if url.username or url.password or url.query or url.fragment:
        raise ValueError("MCP 地址不能包含凭据、查询参数或片段；请使用服务端提供的外部连接地址")
    if host != "localhost":
        try:
            address = ipaddress.ip_address(host)
        except ValueError as exc:
            raise ValueError("IDE MCP 只支持 localhost 或回环 IP 地址") from exc
        mapped = address.ipv4_mapped if isinstance(address, ipaddress.IPv6Address) else None
        if not (mapped or address).is_loopback:
            raise ValueError("IDE MCP 只支持本机回环地址")


def _failure_detail(exc: Exception) -> str:
    if isinstance(exc, ExceptionGroup):
        return "; ".join(_failure_detail(item) for item in exc.exceptions)
    if isinstance(exc, httpx.HTTPStatusError):
        response = exc.response
        detail = f"HTTP {response.status_code}"
        if response.status_code in {401, 403}:
            detail += "：服务要求认证或授权"
        elif response.status_code == 400:
            detail += "：请求被拒绝，入口可能要求内部会话信息"
        elif response.status_code == 404:
            detail += "：该路径不是可用的 MCP 入口"
        elif response.is_redirect:
            detail += "：该地址返回重定向，请使用服务端提供的完整 MCP 地址"
        return detail
    return str(exc) or type(exc).__name__


async def probe_mcp_endpoint(
    endpoint: str,
    transport: RemoteMcpTransport,
    *,
    timeout: float = 2.0,
) -> tuple[bool, str]:
    try:
        validate_local_mcp_endpoint(endpoint)
    except ValueError as exc:
        return False, str(exc)

    def sse_http_client(
        headers: dict[str, str] | None = None,
        timeout: httpx.Timeout | None = None,
        auth: httpx.Auth | None = None,
    ) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            headers=headers, timeout=timeout, auth=auth,
            follow_redirects=False, trust_env=False,
        )

    async def validate_http_response(response: httpx.Response) -> None:
        if response.request.method == "POST" and response.status_code == 200:
            content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
            if content_type not in {"application/json", "text/event-stream"}:
                raise ValueError(f"服务返回的响应类型不是 MCP：{content_type or '(empty)'}")

    try:
        async with asyncio.timeout(timeout):
            async with httpx.AsyncClient(
                timeout=timeout, follow_redirects=False, trust_env=False,
                event_hooks={"response": [validate_http_response]},
            ) as client:
                context = (
                    sse_client(
                        endpoint, timeout=timeout, sse_read_timeout=timeout,
                        httpx_client_factory=sse_http_client,
                    )
                    if transport == "sse"
                    else streamable_http_client(endpoint, http_client=client)
                )
                async with context as streams, ClientSession(
                    streams[0], streams[1],
                    read_timeout_seconds=timedelta(seconds=timeout),
                ) as session:
                    result = await session.initialize()
                    await session.list_tools()
        return True, f"MCP 握手成功：{result.serverInfo.name} ({transport})"
    except TimeoutError:
        return False, f"MCP 握手超时（{timeout:g} 秒），请确认服务支持外部客户端及所选协议"
    except (httpx.HTTPError, McpError, OSError, ValueError, ExceptionGroup) as exc:
        return False, f"MCP 握手失败：{_failure_detail(exc)}"
