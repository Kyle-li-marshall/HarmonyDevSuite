import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import psutil
import pytest
from fastapi.testclient import TestClient
from main import app
from routes import mcp_library


def _client() -> TestClient:
    token = app.state.container.session_token_store.load_or_create()
    return TestClient(
        app,
        base_url="http://127.0.0.1",
        headers={"X-Suite-Session": token},
    )


def test_mcp_instance_lifecycle_and_secret_masking(tmp_path, monkeypatch):
    monkeypatch.setattr(mcp_library, "DATA_FILE", tmp_path / "mcp_library.json")
    client = _client()

    library = client.get("/api/mcp-library")
    assert library.status_code == 200
    assert any(item["id"] == "hypium" for item in library.json()["templates"])

    created = client.post("/api/mcp-library/instances", json={
        "templateId": "hypium",
        "name": "Local Hypium",
        "transport": "stdio",
        "command": "python3",
        "args": ["server.py"],
        "env": {"DEVICE_TOKEN": "secret"},
        "enabled": True,
        "scope": "scenario",
    })
    assert created.status_code == 200
    instance = created.json()
    assert instance["env"]["DEVICE_TOKEN"] == "••••••••"
    assert instance["configuredEnvKeys"] == ["DEVICE_TOKEN"]

    health = client.post(f"/api/mcp-library/instances/{instance['id']}/health")
    assert health.status_code == 200
    assert health.json()["healthStatus"] == "ready"

    binding = client.put("/api/mcp-library/bindings/demo", json={
        "scenarioId": "demo",
        "instanceIds": [instance["id"]],
    })
    assert binding.status_code == 200

    deleted = client.delete(f"/api/mcp-library/instances/{instance['id']}")
    assert deleted.status_code == 200
    final = client.get("/api/mcp-library").json()
    assert final["instances"] == []
    assert final["bindings"][0]["instanceIds"] == []


def test_harmonyos_developer_knowledge_template(tmp_path, monkeypatch):
    monkeypatch.setattr(mcp_library, "DATA_FILE", tmp_path / "mcp_library.json")
    client = _client()

    response = client.get("/api/mcp-library")

    assert response.status_code == 200
    template = next(
        item
        for item in response.json()["templates"]
        if item["id"] == "harmonyos-developer-knowledge"
    )
    assert template["transport"] == "streamable-http"
    assert template["url"] == "https://connect-api.cloud.huawei.com/api/developerknowledge/mcp"
    assert template["envKeys"] == []
    assert [tool["name"] for tool in template["tools"]] == [
        "searchDocuments",
        "getDocumentsById",
    ]


def test_install_developer_knowledge_mcp_for_deveco_code_globally(tmp_path, monkeypatch):
    monkeypatch.setattr(mcp_library, "DATA_FILE", tmp_path / "mcp_library.json")
    monkeypatch.setattr(mcp_library, "HOME_DIR", tmp_path / "home")
    monkeypatch.setattr(mcp_library.shutil, "which", lambda command: f"/bin/{command}")
    client = _client()

    response = client.post("/api/mcp-library/templates/harmonyos-developer-knowledge/install", json={
        "agent": "deveco-code",
        "scope": "global",
    })

    assert response.status_code == 200
    instance = response.json()
    assert instance["agentType"] == "deveco-code"
    assert instance["scope"] == "global"
    assert instance["healthStatus"] == "configured"
    config_path = tmp_path / "home/.config/deveco/deveco.jsonc"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    assert config["mcp"]["harmonyos-developer-knowledge"] == {
        "type": "remote",
        "url": "https://connect-api.cloud.huawei.com/api/developerknowledge/mcp",
        "enabled": True,
    }

    repeated = client.post("/api/mcp-library/templates/harmonyos-developer-knowledge/install", json={
        "agent": "deveco-code",
        "scope": "global",
    })
    assert repeated.status_code == 200
    assert repeated.json()["id"] == instance["id"]

    deleted = client.delete(f"/api/mcp-library/instances/{instance['id']}")
    assert deleted.status_code == 200
    assert "mcp" not in json.loads(config_path.read_text(encoding="utf-8"))


def test_developer_knowledge_mcp_does_not_overwrite_conflict(tmp_path, monkeypatch):
    monkeypatch.setattr(mcp_library, "DATA_FILE", tmp_path / "mcp_library.json")
    monkeypatch.setattr(mcp_library.shutil, "which", lambda command: f"/bin/{command}")
    project = tmp_path / "HarmonyApp"
    config_path = project / ".opencode/opencode.json"
    config_path.parent.mkdir(parents=True)
    existing = {"type": "remote", "url": "https://example.test/other-mcp", "enabled": True}
    config_path.write_text(json.dumps({"mcp": {"harmonyos-developer-knowledge": existing}}), encoding="utf-8")
    client = _client()

    response = client.post("/api/mcp-library/templates/harmonyos-developer-knowledge/install", json={
        "agent": "opencode",
        "projectPath": str(project),
    })

    assert response.status_code == 409
    config = json.loads(config_path.read_text(encoding="utf-8"))
    assert config["mcp"]["harmonyos-developer-knowledge"] == existing


def test_binding_rejects_unknown_instance(tmp_path, monkeypatch):
    monkeypatch.setattr(mcp_library, "DATA_FILE", tmp_path / "mcp_library.json")
    client = _client()
    response = client.put("/api/mcp-library/bindings/demo", json={
        "scenarioId": "demo",
        "instanceIds": ["missing"],
    })
    assert response.status_code == 400


def test_install_deveco_mcp_for_deveco_code_project(tmp_path, monkeypatch):
    monkeypatch.setattr(mcp_library, "DATA_FILE", tmp_path / "mcp_library.json")
    monkeypatch.setattr(mcp_library, "HOME_DIR", tmp_path / "home")
    monkeypatch.setattr(mcp_library.shutil, "which", lambda command: f"/bin/{command}")
    monkeypatch.setattr(mcp_library, "_probe_instance", lambda instance: ("ready", "startup check passed"))
    project = tmp_path / "HarmonyApp"
    project.mkdir()
    (project / "build-profile.json5").write_text("{}", encoding="utf-8")
    client = _client()

    response = client.post("/api/mcp-library/templates/deveco-cli/install", json={
        "agent": "deveco-code",
        "scope": "project",
        "projectPath": str(project),
    })

    assert response.status_code == 200
    instance = response.json()
    assert instance["agentType"] == "deveco-code"
    assert instance["projectPath"] == str(project.resolve())
    config_path = project / ".deveco/deveco.jsonc"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    assert config["mcp"]["deveco-mcp"]["command"] == [
        "npx",
        "-y",
        "@deveco-codegenie/mcp",
    ]
    assert config["mcp"]["deveco-mcp"]["environment"]["PROJECT_PATH"] == str(project.resolve())

    deleted = client.delete(f"/api/mcp-library/instances/{instance['id']}")
    assert deleted.status_code == 200
    config = json.loads(config_path.read_text(encoding="utf-8"))
    assert "mcp" not in config


def test_install_deveco_mcp_does_not_overwrite_conflict(tmp_path, monkeypatch):
    monkeypatch.setattr(mcp_library, "DATA_FILE", tmp_path / "mcp_library.json")
    monkeypatch.setattr(mcp_library.shutil, "which", lambda command: f"/bin/{command}")
    monkeypatch.setattr(mcp_library, "_probe_instance", lambda instance: ("ready", "startup check passed"))
    project = tmp_path / "HarmonyApp"
    config_path = project / ".opencode/opencode.json"
    config_path.parent.mkdir(parents=True)
    (project / "build-profile.json5").write_text("{}", encoding="utf-8")
    config_path.write_text(json.dumps({"mcp": {"deveco-mcp": {"type": "remote", "url": "http://example.test"}}}), encoding="utf-8")
    client = _client()

    response = client.post("/api/mcp-library/templates/deveco-cli/install", json={
        "agent": "opencode",
        "scope": "project",
        "projectPath": str(project),
    })

    assert response.status_code == 409
    config = json.loads(config_path.read_text(encoding="utf-8"))
    assert config["mcp"]["deveco-mcp"]["url"] == "http://example.test"


def test_install_android_studio_mcp_for_opencode_project(tmp_path, monkeypatch):
    monkeypatch.setattr(mcp_library, "DATA_FILE", tmp_path / "mcp_library.json")
    monkeypatch.setattr(mcp_library.shutil, "which", lambda command: f"/bin/{command}")
    monkeypatch.setattr(mcp_library, "_android_studio_server_status", AsyncMock(return_value=(True, "detected")))
    monkeypatch.setattr(mcp_library, "_probe_android_studio_instance", AsyncMock(return_value=("ready", "connected")))
    project = tmp_path / "AndroidApp"
    project.mkdir()
    (project / "settings.gradle.kts").write_text("", encoding="utf-8")
    client = _client()

    response = client.post("/api/mcp-library/templates/android-studio/install", json={
        "agent": "opencode",
        "scope": "project",
        "projectPath": str(project),
        "endpoint": "http://127.0.0.1:45678/sse",
    })

    assert response.status_code == 200
    instance = response.json()
    assert instance["healthStatus"] == "ready"
    assert instance["transport"] == "sse"
    config_path = project / ".opencode/opencode.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    assert config["mcp"]["android-studio"] == {
        "type": "remote",
        "url": "http://127.0.0.1:45678/sse",
        "enabled": True,
    }

    deleted = client.delete(f"/api/mcp-library/instances/{instance['id']}")
    assert deleted.status_code == 200
    assert "mcp" not in json.loads(config_path.read_text(encoding="utf-8"))


def test_android_studio_mcp_does_not_overwrite_conflict(tmp_path, monkeypatch):
    monkeypatch.setattr(mcp_library, "DATA_FILE", tmp_path / "mcp_library.json")
    monkeypatch.setattr(mcp_library.shutil, "which", lambda command: f"/bin/{command}")
    monkeypatch.setattr(mcp_library, "_android_studio_server_status", AsyncMock(return_value=(True, "detected")))
    project = tmp_path / "AndroidApp"
    config_path = project / ".deveco/deveco.jsonc"
    config_path.parent.mkdir(parents=True)
    (project / "build.gradle").write_text("", encoding="utf-8")
    config_path.write_text(json.dumps({"mcp": {"android-studio": {"type": "remote", "url": "http://example.test"}}}), encoding="utf-8")
    client = _client()

    response = client.post("/api/mcp-library/templates/android-studio/install", json={
        "agent": "deveco-code",
        "scope": "project",
        "projectPath": str(project),
        "endpoint": "http://127.0.0.1:45678/sse",
    })

    assert response.status_code == 409
    config = json.loads(config_path.read_text(encoding="utf-8"))
    assert config["mcp"]["android-studio"]["url"] == "http://example.test"


def test_android_studio_listeners_preserve_ipv6_and_report_permissions(monkeypatch):
    def listener(host, port):
        return SimpleNamespace(status=psutil.CONN_LISTEN, laddr=SimpleNamespace(ip=host, port=port))

    studio = SimpleNamespace(
        info={"pid": 1, "name": "studio", "exe": "", "cmdline": []},
        net_connections=lambda **kwargs: [
            listener("::1", 1234), listener("::127.0.0.1", 1235),
            listener("0.0.0.0", 1236), listener("::ffff:127.0.0.1", 1237),
        ],
    )

    def denied(**kwargs):
        raise psutil.AccessDenied(pid=2)

    protected = SimpleNamespace(
        info={"pid": 2, "name": "studio", "exe": "", "cmdline": []},
        net_connections=denied,
    )
    monkeypatch.setattr(psutil, "process_iter", lambda attrs: [studio, protected])
    endpoints, diagnostics = mcp_library._android_studio_listeners()

    assert set(endpoints) == {
        "http://[::1]:1234", "http://127.0.0.1:1235",
        "http://127.0.0.1:1236", "http://127.0.0.1:1237",
    }
    assert "无权读取" in diagnostics[0]


@pytest.mark.asyncio
async def test_android_studio_discovery_supports_streamable_http(monkeypatch):
    monkeypatch.setattr(mcp_library, "_android_studio_listeners", lambda: (["http://[::1]:1234"], []))

    async def probe(endpoint, transport):
        return (endpoint.endswith("/stream"), "initialized" if endpoint.endswith("/stream") else "HTTP 404")

    monkeypatch.setattr(mcp_library, "_android_studio_server_status", probe)
    result = await mcp_library._discover_android_studio_mcp()

    assert result["running"] is True
    assert result["endpoint"] == "http://[::1]:1234/stream"
    assert result["transport"] == "streamable-http"


@pytest.mark.asyncio
async def test_android_studio_discovery_does_not_infer_disabled_server(monkeypatch):
    monkeypatch.setattr(mcp_library, "_android_studio_listeners", lambda: (["http://127.0.0.1:1234"], []))
    monkeypatch.setattr(
        mcp_library, "_android_studio_server_status",
        AsyncMock(return_value=(False, "HTTP 400: Missing or invalid conversation ID")),
    )
    result = await mcp_library._discover_android_studio_mcp()

    assert result["running"] is False
    assert result["endpoint"] == ""
    assert "不代表 MCP 开关未开启" in result["detail"]
    assert len(result["diagnostics"]) == 3
    assert all("conversation ID" in detail for detail in result["diagnostics"])


def test_android_studio_manual_probe_passes_exact_endpoint_and_transport(monkeypatch):
    probe = AsyncMock(return_value=(True, "initialized"))
    monkeypatch.setattr(mcp_library, "_android_studio_server_status", probe)

    response = _client().post("/api/mcp-library/android-studio/probe", json={
        "endpoint": "http://[::1]:1234/custom/mcp",
        "transport": "streamable-http",
    })

    assert response.status_code == 200
    assert response.json()["endpoint"] == "http://[::1]:1234/custom/mcp"
    assert response.json()["transport"] == "streamable-http"
    probe.assert_awaited_once_with("http://[::1]:1234/custom/mcp", "streamable-http")


def test_android_studio_install_preserves_http_transport(tmp_path, monkeypatch):
    monkeypatch.setattr(mcp_library, "DATA_FILE", tmp_path / "mcp_library.json")
    monkeypatch.setattr(mcp_library, "HOME_DIR", tmp_path / "home")
    monkeypatch.setattr(mcp_library, "_which", lambda command: f"/bin/{command}")
    probe = AsyncMock(return_value=(True, "initialized"))
    monkeypatch.setattr(mcp_library, "_android_studio_server_status", probe)
    monkeypatch.setattr(mcp_library, "_probe_android_studio_instance", AsyncMock(return_value=("ready", "connected")))

    response = _client().post("/api/mcp-library/templates/android-studio/install", json={
        "agent": "opencode", "scope": "global",
        "endpoint": "http://127.0.0.1:1234/custom/mcp", "transport": "streamable-http",
    })

    assert response.status_code == 200
    assert response.json()["transport"] == "streamable-http"
    config = json.loads((tmp_path / "home/.config/opencode/opencode.json").read_text(encoding="utf-8"))
    assert config["mcp"]["android-studio"]["url"] == "http://127.0.0.1:1234/custom/mcp"
    probe.assert_awaited_once_with("http://127.0.0.1:1234/custom/mcp", "streamable-http")


def test_android_studio_install_rejects_failed_handshake_before_writing(tmp_path, monkeypatch):
    monkeypatch.setattr(mcp_library, "HOME_DIR", tmp_path / "home")
    monkeypatch.setattr(mcp_library, "_which", lambda command: f"/bin/{command}")
    monkeypatch.setattr(mcp_library, "_android_studio_server_status", AsyncMock(return_value=(False, "HTTP 400")))

    response = _client().post("/api/mcp-library/templates/android-studio/install", json={
        "agent": "opencode", "scope": "global", "endpoint": "http://127.0.0.1:1234/mcp",
    })

    assert response.status_code == 400
    assert response.json()["detail"] == "HTTP 400"
    assert not (tmp_path / "home").exists()


@pytest.mark.parametrize("template", ["android-studio", "deveco-mcp", "homegraph"])
def test_opencode_mcp_health_uses_configured_database(tmp_path, monkeypatch, template):
    database = str(tmp_path / "suite.db")
    monkeypatch.setenv("OPENCODE_DB", database)
    monkeypatch.setattr(mcp_library, "_which", lambda command: f"/bin/{command}")
    monkeypatch.setattr(mcp_library, "_probe_deveco_compatibility", lambda path: (True, "compatible"))
    monkeypatch.setattr(mcp_library, "_android_studio_server_status", AsyncMock(return_value=(True, "connected")))

    def fake_run(command, **kwargs):
        assert command == ["/bin/opencode", "mcp", "list"]
        assert kwargs["env"]["OPENCODE_DB"] == database
        return SimpleNamespace(returncode=0, stdout=f"{template} connected", stderr="")

    monkeypatch.setattr(mcp_library.subprocess, "run", fake_run)
    instance = {"agentType": "opencode", "url": "http://127.0.0.1:1234/sse"}
    if template == "android-studio":
        status, _ = asyncio.run(mcp_library._probe_android_studio_instance(instance))
    elif template == "deveco-mcp":
        status, _ = mcp_library._probe_instance(instance)
    else:
        status, _ = mcp_library._probe_homegraph_instance(instance)
    assert status == "ready"


def test_install_homegraph_mcp_configures_agent_globally(tmp_path, monkeypatch):
    monkeypatch.setattr(mcp_library, "DATA_FILE", tmp_path / "mcp_library.json")
    monkeypatch.setattr(mcp_library, "HOME_DIR", tmp_path / "home")
    monkeypatch.setattr(mcp_library.shutil, "which", lambda command: f"/bin/{command}")
    monkeypatch.setattr(mcp_library, "homegraph_command", lambda: ["homegraph"])
    monkeypatch.setattr(mcp_library, "_probe_homegraph_instance", lambda instance: ("ready", "connected"))
    client = _client()

    response = client.post("/api/mcp-library/templates/homegraph/install", json={
        "agent": "deveco-code",
    })

    assert response.status_code == 200
    instance = response.json()
    assert instance["healthStatus"] == "ready"
    assert instance["scope"] == "global"
    assert instance["projectPath"] == ""
    config_path = tmp_path / "home/.config/deveco/deveco.jsonc"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    assert config["mcp"]["homegraph"] == {
        "type": "local",
        "command": ["homegraph", "serve", "--mcp"],
        "enabled": True,
    }

    deleted = client.delete(f"/api/mcp-library/instances/{instance['id']}")
    assert deleted.status_code == 200
    assert "mcp" not in json.loads(config_path.read_text(encoding="utf-8"))


def test_install_deveco_cli_on_explicit_request(tmp_path, monkeypatch):
    installed = {"value": False}

    def fake_which(command):
        if command == "npm":
            return "/bin/npm"
        if command == "devecocli" and installed["value"]:
            return "/bin/devecocli"
        return None

    def fake_run(command, **kwargs):
        assert command == ["/bin/npm", "install", "-g", "@deveco-test/deveco-cli@latest"]
        installed["value"] = True
        return SimpleNamespace(returncode=0, stdout="installed", stderr="")

    monkeypatch.setattr(mcp_library.shutil, "which", fake_which)
    monkeypatch.setattr(mcp_library.subprocess, "run", fake_run)
    monkeypatch.setattr(mcp_library, "_probe_deveco_compatibility", lambda: (True, "compatible"))
    client = _client()

    response = client.post("/api/mcp-library/deveco-cli/install")

    assert response.status_code == 200
    assert response.json() == {
        "installed": True,
        "executable": "/bin/devecocli",
        "compatible": True,
        "detail": "compatible",
    }


def test_import_mcp_servers_json_and_skip_duplicate(tmp_path, monkeypatch):
    monkeypatch.setattr(mcp_library, "DATA_FILE", tmp_path / "mcp_library.json")
    client = _client()
    payload = {
        "config": {
            "mcpServers": {
                "filesystem": {
                    "command": "npx",
                    "args": ["-y", "@modelcontextprotocol/server-filesystem", "/workspace"],
                    "env": {"TOKEN": "secret"},
                },
                "remote-tools": {
                    "url": "http://127.0.0.1:3000/mcp",
                },
            },
        },
        "scope": "global",
    }

    imported = client.post("/api/mcp-library/instances/import", json=payload)

    assert imported.status_code == 200
    result = imported.json()
    assert len(result["created"]) == 2
    filesystem = next(item for item in result["created"] if item["name"] == "filesystem")
    assert filesystem["command"] == "npx"
    assert filesystem["args"][-1] == "/workspace"
    assert filesystem["env"]["TOKEN"] == "••••••••"
    remote = next(item for item in result["created"] if item["name"] == "remote-tools")
    assert remote["transport"] == "streamable-http"

    duplicate = client.post("/api/mcp-library/instances/import", json=payload)
    assert duplicate.status_code == 200
    assert duplicate.json()["created"] == []
    assert sorted(duplicate.json()["skipped"]) == ["filesystem", "remote-tools"]


def test_import_opencode_mcp_json_command_array(tmp_path, monkeypatch):
    monkeypatch.setattr(mcp_library, "DATA_FILE", tmp_path / "mcp_library.json")
    client = _client()

    response = client.post("/api/mcp-library/instances/import", json={
        "config": {
            "$schema": "https://opencode.ai/config.json",
            "mcp": {
                "homegraph": {
                    "type": "local",
                    "command": ["homegraph", "serve", "--mcp"],
                    "environment": {"PROJECT_PATH": "/workspace"},
                    "enabled": False,
                },
            },
        },
        "scope": "project",
    })

    assert response.status_code == 200
    instance = response.json()["created"][0]
    assert instance["name"] == "homegraph"
    assert instance["transport"] == "stdio"
    assert instance["command"] == "homegraph"
    assert instance["args"] == ["serve", "--mcp"]
    assert instance["enabled"] is False
    assert instance["scope"] == "project"
