import json
import queue
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from tools.mcp_http import probe_mcp_endpoint


@pytest.fixture
def mcp_server():
    requests = []
    events = queue.Queue()
    stopped = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def do_GET(self):
            if self.path in {"/legacy/sse", "/stalled/sse"}:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                try:
                    if self.path == "/legacy/sse":
                        self.wfile.write(b"event: endpoint\ndata: /legacy/messages\n\n")
                        self.wfile.flush()
                    while not stopped.is_set():
                        try:
                            message = events.get(timeout=0.1)
                        except queue.Empty:
                            continue
                        self.wfile.write(f"event: message\ndata: {message}\n\n".encode())
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    return
                return
            self.send_response(400)
            self.end_headers()

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append((self.path, body))
            if self.path == "/private/mcp":
                self.send_response(401)
                self.end_headers()
                return
            if self.path == "/web-page":
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(b"<html>not an MCP server</html>")
                return
            if body["method"] == "notifications/initialized":
                self.send_response(202)
                self.end_headers()
                return
            if body["method"] == "tools/list":
                result = {"tools": []}
            else:
                result = {
                    "protocolVersion": body["params"]["protocolVersion"],
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "test-ide", "version": "1.0"},
                }
            response = json.dumps({"jsonrpc": "2.0", "id": body["id"], "result": result})
            if self.path == "/legacy/messages":
                events.put(response)
                self.send_response(202)
                self.end_headers()
                return
            as_sse = self.path == "/custom/stream"
            payload = (f"event: message\ndata: {response}\n\n" if as_sse else response).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream" if as_sse else "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", requests
    finally:
        stopped.set()
        server.shutdown()
        server.server_close()
        thread.join()


@pytest.mark.asyncio
@pytest.mark.parametrize("path", ["/custom/mcp", "/custom/stream"])
async def test_probe_initializes_real_http_mcp_on_exact_path(mcp_server, path):
    base, requests = mcp_server
    running, detail = await probe_mcp_endpoint(base + path, "streamable-http")

    assert running is True
    assert "test-ide" in detail
    assert requests[0][0] == path
    assert [body["method"] for _, body in requests] == ["initialize", "notifications/initialized", "tools/list"]


@pytest.mark.asyncio
async def test_probe_preserves_legacy_sse_handshake(mcp_server):
    base, requests = mcp_server
    running, detail = await probe_mcp_endpoint(base + "/legacy/sse", "sse")

    assert running is True
    assert "test-ide" in detail
    assert all(path == "/legacy/messages" for path, _ in requests)
    assert [body["method"] for _, body in requests] == ["initialize", "notifications/initialized", "tools/list"]


@pytest.mark.asyncio
async def test_probe_does_not_accept_sse_headers_without_handshake(mcp_server):
    base, _ = mcp_server
    running, detail = await probe_mcp_endpoint(base + "/stalled/sse", "sse", timeout=0.2)

    assert running is False
    assert "超时" in detail


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("path", "transport", "expected"),
    [
        ("/private/mcp", "streamable-http", "HTTP 401"),
        ("/sse", "sse", "HTTP 400"),
        ("/web-page", "streamable-http", "MCP 握手失败"),
    ],
)
async def test_probe_rejects_non_mcp_and_reports_http_errors(mcp_server, path, transport, expected):
    base, _ = mcp_server
    running, detail = await probe_mcp_endpoint(base + path, transport)

    assert running is False
    assert expected in detail


@pytest.mark.asyncio
@pytest.mark.parametrize("endpoint", [
    "https://example.com/mcp", "http://192.168.1.2/mcp",
    "http://user:password@localhost/mcp", "http://localhost/mcp?token=secret",
    "http://localhost:bad/mcp", "file:///tmp/mcp",
])
async def test_probe_rejects_nonlocal_or_credential_urls(endpoint):
    running, detail = await probe_mcp_endpoint(endpoint, "streamable-http")

    assert running is False
    assert "secret" not in detail
    assert "password" not in detail
