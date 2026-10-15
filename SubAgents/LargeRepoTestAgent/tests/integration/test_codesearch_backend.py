import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

from large_repo_test_agent.backends.codesearch import backend_root, build
from large_repo_test_agent.contracts.cases import normalize_cases
from large_repo_test_agent.evidence import service
from large_repo_test_agent.evidence.contracts import from_case
from large_repo_test_agent.indexing.builder import build_index
from large_repo_test_agent.retrieval.engine import Repository
from large_repo_test_agent.util import AgentError, file_hash


def test_backend_missing_does_not_silently_fallback(config):
    config.graph_mode = "on_demand"
    config.retrieval_backend = "codesearch"
    config.codesearch_command = ["unused"]
    build_index(config)
    with Repository(config) as repo:
        with pytest.raises(AgentError, match="backend build"):
            repo.search("pinMessage")
    config.backend_fallback = True
    with Repository(config) as repo:
        result = repo.search("pinMessage")
        assert result["hits"] and result["fallback_used"]
        assert result["backend_failure"]["code"] == "backend_not_built"


def test_failed_backend_build_never_publishes(config):
    config.graph_mode = "on_demand"
    config.codesearch_command = [sys.executable, "-c", "raise SystemExit(7)"]
    originals = {str(p): file_hash(p) for p in config.repo_path.rglob("*") if p.is_file()}
    build_index(config)
    with Repository(config) as repo:
        with pytest.raises(AgentError, match="build failed"):
            build(repo)
        assert not (backend_root(config) / (repo.snapshot + ".json")).exists()
    assert list(backend_root(config).glob("build-*/failed.json"))
    failure = json.loads(next(backend_root(config).glob("build-*/failed.json")).read_text())
    assert failure["phase"] == "analyze"
    assert failure["error"]["returncode"] == 7
    assert originals == {str(p): file_hash(p) for p in config.repo_path.rglob("*") if p.is_file()}


@pytest.mark.skipif(
    not os.environ.get("LRTA_CODESEARCH_BIN"),
    reason="Explicit installed CodeSearch integration test",
)
def test_actual_codesearch_build_search_and_context(config, cases_doc):
    config.graph_mode = "on_demand"
    config.retrieval_backend = "codesearch"
    config.codesearch_command = ["node", str(Path(os.environ["LRTA_CODESEARCH_BIN"]).resolve())]
    config.backend_timeout_seconds = 120
    originals = {str(p): file_hash(p) for p in config.repo_path.rglob("*") if p.is_file()}
    build_index(config)
    with Repository(config) as repo:
        binding = build(repo)
        assert binding["snapshot"] == repo.snapshot
        assert binding["health_check"]["status"] == "passed"
        assert binding["health_check"]["fresh_process"]
        hits = repo.search("pinMessage")["hits"]
        assert hits
        assert hits[0]["entity"]["name"] == "pinMessage"
        assert hits[0]["match_line"] == hits[0]["entity"]["start_line"]
        assert all(h["external_provenance"]["snapshot"] == repo.snapshot for h in hits)
        capability = repo.backend().capabilities()
        assert "bm25" in capability["tools"] and "context" in capability["tools"]
        relations = repo.backend().neighbors(hits[0]["entity"], "both", 10)
        edges = relations["edges"]
        # Assert provider edges before native fallback can conceal a broken upstream graph.
        assert any(repo.entity(e["src"])["name"] == "onPinClick" for e in edges)
        assert any(repo.entity(e["dst"])["name"] == "updatePinnedMessages" for e in edges)
        assert all(e["extractor"] == "codesearch-context" for e in edges)
        graph = repo.traverse([hits[0]["entity"]["uid"]], depth=1, kinds=["calls"])
        assert graph["edges"] or graph["frontier"]
        assert repo.read(hits[0]["entity"]["uid"])["text"]
    service.create(config, from_case(normalize_cases(cases_doc)[0]), "external")
    delivery = service.next_packet(config, "external")
    assert service.status(config, "external")["evidence_count"] > 0
    service.submit(
        config,
        "external",
        {
            "schema": "lrta.evidence-feedback/v1",
            "task_id": "external",
            "delivery_id": delivery["delivery_id"],
            "outcome": "partial",
            "updates": [],
            "exploration": {},
        },
    )
    assert service.status(config, "external", export=True)["coverage_status"] == "partial"
    assert originals == {str(p): file_hash(p) for p in config.repo_path.rglob("*") if p.is_file()}


@pytest.mark.skipif(
    not os.environ.get("LRTA_CODESEARCH_BIN"),
    reason="Explicit installed CodeSearch integration test",
)
def test_actual_codesearch_module_incremental_build(config):
    config.graph_mode = "on_demand"
    config.retrieval_backend = "codesearch"
    config.codesearch_command = ["node", str(Path(os.environ["LRTA_CODESEARCH_BIN"]).resolve())]
    config.backend_timeout_seconds = 120
    build_index(config)
    with Repository(config) as repo:
        original = build(repo, "modules")
        assert repo.search("pinMessage")["hits"]
    source = config.repo_path / "core/MessagesController.java"
    source.write_text(source.read_text().replace("pinMessage", "pinSelectedMessage"))
    build_index(config)
    with Repository(config) as repo:
        old_meta_hash = file_hash(Path(original["index_path"]) / "meta.json")
        current = build(repo, "incremental", Path(original["index_path"]))
        assert current["snapshot"] != original["snapshot"]
        assert file_hash(Path(original["index_path"]) / "meta.json") == old_meta_hash
        hits = repo.search("pinSelectedMessage")["hits"]
        assert hits[0]["entity"]["name"] == "pinSelectedMessage"
        relations = repo.backend().neighbors(hits[0]["entity"], "out", 10)
        assert any(
            repo.entity(e["dst"])["name"] == "updatePinnedMessages" for e in relations["edges"]
        )
    config.codesearch_index = Path(original["index_path"])
    with Repository(config) as repo:
        with pytest.raises(AgentError, match="another snapshot"):
            repo.search("pinMessage")


@pytest.mark.skipif(
    not os.environ.get("LRTA_CODESEARCH_BIN"), reason="Installed CodeSearch regression"
)
def test_repeated_small_module_worker_shutdown(config):
    package = Path(os.environ["LRTA_CODESEARCH_BIN"]).resolve().parents[2]
    pipeline = (package / "dist/core/ingestion/pipeline.js").as_uri()
    script = f"""
process.execArgv = [];
import({json.dumps(pipeline)}).then(async ({{runPipelineFromRepo}}) => {{
  for (let i = 0; i < 12; i++) {{
    const result = await runPipelineFromRepo({json.dumps(str(config.repo_path / "app"))}, () => {{}});
    if (!result.graph.nodeCount) throw new Error('Empty graph');
  }}
}}).catch(error => {{ console.error(error); process.exitCode = 1; }});
"""
    result = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=90)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.skipif(
    not os.environ.get("LRTA_CODESEARCH_BIN"), reason="Installed CodeSearch regression"
)
def test_large_java_file_and_patch_identity(config, monkeypatch):
    from large_repo_test_agent.backends import codesearch

    source = config.repo_path / "core/LargeController.java"
    source.write_text(
        "/*" + "padding " * 70000 + "*/\nclass LargeController {\n"
        " void largeFilePin() { updateLocalPin(); }\n"
        " void updateLocalPin() {}\n"
        " void handle() { firstTarget(); }\n"
        " void handle(int id) { secondTarget(); }\n"
        " void firstTarget() {}\n void secondTarget() {}\n}\n"
    )
    assert source.stat().st_size > 512 * 1024
    config.graph_mode = "on_demand"
    config.retrieval_backend = "codesearch"
    config.codesearch_command = ["node", str(Path(os.environ["LRTA_CODESEARCH_BIN"]).resolve())]
    config.backend_timeout_seconds = 120
    build_index(config)
    with Repository(config) as repo:
        binding = build(repo)
        assert binding["runtime_identity"]["patch_level"]
        hits = repo.search("largeFilePin")["hits"]
        assert hits[0]["entity"]["name"] == "largeFilePin"
        relations = repo.backend().neighbors(hits[0]["entity"], "out", 10)
        assert any(repo.entity(e["dst"])["name"] == "updateLocalPin" for e in relations["edges"])
        for target, source_line in (("firstTarget", 5), ("secondTarget", 6)):
            entity = repo.search(target)["hits"][0]["entity"]
            incoming = repo.backend().neighbors(entity, "in", 10)["edges"]
            assert any(repo.entity(edge["src"])["start_line"] == source_line for edge in incoming)
    monkeypatch.setattr(codesearch, "runtime_identity", lambda command: {"patch_level": "changed"})
    with Repository(config) as repo:
        with pytest.raises(AgentError, match="runtime changed"):
            repo.search("largeFilePin")


@pytest.mark.skipif(not os.environ.get("LRTA_CODESEARCH_BIN"), reason="Reviewed CodeSearch archive")
@pytest.mark.parametrize("installed", ["original", "v3"])
def test_reviewed_archive_patch_application(tmp_path, installed):
    from large_repo_test_agent.backends.codesearch_patches import (
        PATCHED_HASHES,
        PATCHES,
        apply_patches,
    )

    archive = Path(os.environ["LRTA_CODESEARCH_BIN"]).resolve().parents[4] / "codesearch-0.1.0.tgz"
    package = tmp_path / "codesearch"
    with tarfile.open(archive) as stream:
        for name in ("package.json", *PATCHES):
            path = package / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(stream.extractfile("package/" + name).read())
    if installed == "v3":
        adapter = package / "dist/core/kuzu/kuzu-adapter.js"
        source = adapter.read_text()
        for before, after in PATCHES["dist/core/kuzu/kuzu-adapter.js"][1][:10]:
            assert source.count(before) == 1
            source = source.replace(before, after, 1)
        adapter.write_text(source)
        assert file_hash(adapter) == (
            "c5be79b3b8b0753447e23375c28b1e52c77512c4dc8619832336e870bc76bbf4"
        )
    result = apply_patches(package)
    assert result["files"] == PATCHED_HASHES
    assert apply_patches(package) == result


@pytest.mark.skipif(
    not os.environ.get("LRTA_CODESEARCH_BIN"), reason="Installed CodeSearch regression"
)
def test_large_worker_result_merge_does_not_fallback():
    package = Path(os.environ["LRTA_CODESEARCH_BIN"]).resolve().parents[2]
    processor = (package / "dist/core/ingestion/parsing-processor.js").as_uri()
    script = f"""
import({json.dumps(processor)}).then(async ({{processParsing}}) => {{
  const graph = {{addNode() {{}}, addRelationship() {{}}}};
  const symbols = {{add() {{}}}};
  const keys = ['calls', 'imports', 'heritage', 'routes'];
  const first = {{}}, second = {{}};
  for (const key of keys) {{
    first[key] = Array.from({{length: 200000}}, (_, i) => i);
    second[key] = [200000];
  }}
  for (const result of [first, second]) {{
    result.nodes = []; result.relationships = []; result.symbols = [];
  }}
  const pool = {{dispatch: async () => [first, second]}};
  const result = await processParsing(graph, [{{path: 'Probe.java', content: 'class Probe {{}}'}}],
    symbols, new Map(), () => {{}}, pool);
  if (!result) throw new Error('Large merge silently fell back to sequential parsing');
  for (const key of keys) {{
    if (result[key].length !== 200001 || result[key].some((value, i) => value !== i))
      throw new Error('Lost or reordered ' + key);
  }}
}}).catch(error => {{ console.error(error); process.exitCode = 1; }});
"""
    result = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "falling back" not in result.stderr


@pytest.mark.skipif(
    not os.environ.get("LRTA_CODESEARCH_BIN"), reason="Installed CodeSearch regression"
)
def test_query_results_are_released_before_connection_shutdown():
    package = Path(os.environ["LRTA_CODESEARCH_BIN"]).resolve().parents[2]
    adapter = (package / "dist/core/kuzu/kuzu-adapter.js").as_uri()
    script = f"""
import({json.dumps(adapter)}).then(async ({{initKuzu, closeKuzu}}) => {{
  for (let i = 0; i < 30; i++) {{
    const {{conn}} = await initKuzu(':memory:');
    const unread = await conn.query('RETURN 1');
    const read = await conn.query('RETURN 2');
    await read.getAll();
    if (!read._isClosed) throw new Error('Consumed result was not released');
    await closeKuzu();
    if (!unread._isClosed) throw new Error('Unread result outlived the connection');
    global.gc();
  }}
}}).catch(error => {{ console.error(error); process.exitCode = 1; }});
"""
    result = subprocess.run(
        ["node", "--expose-gc", "-e", script], capture_output=True, text=True, timeout=60
    )
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.skipif(
    not os.environ.get("LRTA_CODESEARCH_BIN"), reason="Installed CodeSearch regression"
)
def test_failed_health_check_preserves_published_index(config, monkeypatch):
    config.graph_mode = "on_demand"
    config.retrieval_backend = "codesearch"
    config.codesearch_command = ["node", str(Path(os.environ["LRTA_CODESEARCH_BIN"]).resolve())]
    config.backend_timeout_seconds = 120
    build_index(config)
    with Repository(config) as repo:
        binding = build(repo)
        pointer = backend_root(config) / (repo.snapshot + ".json")
        published = pointer.read_bytes()

        def fail(*args):
            raise AgentError("backend_verification_failed", "Injected health check failure")

        monkeypatch.setattr("large_repo_test_agent.backends.codesearch.verify_index", fail)
        with pytest.raises(AgentError, match="Injected"):
            build(repo)
        assert pointer.read_bytes() == published
        assert json.loads(pointer.read_text())["index_path"] == binding["index_path"]
        failures = [
            json.loads(path.read_text())
            for path in backend_root(config).glob("build-*/failed.json")
        ]
        assert any(item["phase"] == "verification" and not item["published"] for item in failures)
