from __future__ import annotations

import json
import os
import re
import shutil
import time
import uuid
from pathlib import Path

from ..context.collector import collect, estimated_tokens
from ..retrieval.engine import Repository
from ..storage.database import connect
from ..telemetry import labels, measured
from ..util import AgentError, atomic_json, digest, file_hash, file_lock, json_text, read_json
from .contracts import EXPANSION, FEEDBACK, REQUEST, validate
from .coverage import validate_checks


def task_path(config, task_id: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", task_id):
        raise AgentError(
            "invalid_task_id", "Task IDs must use letters, digits, underscore or hyphen"
        )
    return config.runtime_dir / "tasks" / task_id


def policy(config) -> dict:
    keys = (
        "context_tokens",
        "context_graph_tokens",
        "context_max_reads",
        "context_frontier_limit",
        "context_graph_depth",
        "context_graph_nodes",
        "context_graph_edges",
        "context_graph_fanout",
        "context_read_lines",
        "require_source_checks",
        "max_no_progress_rounds",
        "max_context_rounds",
        "max_total_context_tokens",
        "search_shard_limit",
        "retrieval_backend",
        "backend_fallback",
        "resource_locales",
        "aliases",
        "codesearch_command",
        "backend_timeout_seconds",
        "backend_max_bytes",
        "lease_seconds",
    )
    return {
        **{key: getattr(config, key) for key in keys},
        "codesearch_index": str(config.codesearch_index) if config.codesearch_index else None,
    }


def event(db, kind: str, data: dict):
    db.execute(
        "INSERT INTO events(time,kind,data) VALUES(?,?,?)", (time.time(), kind, json_text(data))
    )


class Task:
    def __init__(self, config, task_id: str):
        self.config, self.task_id = config, task_id
        self.root = task_path(config, task_id)
        self.meta = read_json(self.root / "task.json")
        if self.meta["repo_id"] != config.repo_id:
            raise AgentError("task_repository_mismatch", "Task belongs to another repository")
        self.request = read_json(self.root / "input.json")
        if digest(self.request) != self.meta["input_digest"]:
            raise AgentError("artifact_changed", "Frozen evidence request was modified")
        if not (self.root / "state.sqlite").is_file():
            raise AgentError("task_state_missing", "Task state database is unavailable")
        self.db = connect(self.root / "state.sqlite")
        self.state = json.loads(self.db.execute("SELECT content FROM state").fetchone()[0])
        if self.state["meta_digest"] != digest(self.meta):
            self.db.close()
            raise AgentError("artifact_changed", "Frozen task metadata was modified")

    def __enter__(self):
        self.metric_labels = labels(
            task_id=self.task_id, case_id=self.request["id"], completed_rounds=self.state["rounds"]
        )
        self.metric_labels.__enter__()
        return self

    def __exit__(self, *args):
        try:
            self.db.close()
        finally:
            self.metric_labels.__exit__(*args)

    def assert_policy(self):
        if self.meta["policy"] != policy(self.config):
            raise AgentError(
                "task_policy_changed", "Use a new task after changing retrieval policy"
            )
        with Repository(self.config, self.meta["snapshot"]) as repo:
            if file_hash(repo.root / "manifest.json") != self.meta["manifest_sha256"]:
                raise AgentError("task_snapshot_changed", "Frozen index manifest changed")
            if self.config.retrieval_backend == "codesearch":
                from ..backends.codesearch import binding_for

                if digest(binding_for(repo)[1]) != self.meta["backend_identity"]:
                    raise AgentError(
                        "task_backend_changed",
                        "CodeSearch index binding changed; create a new task",
                    )

    def evidence(self) -> dict:
        result = {}
        for row in self.db.execute("SELECT * FROM evidence ORDER BY rowid"):
            value = json.loads(row["content"])
            if digest(value) != row["digest"]:
                raise AgentError("artifact_changed", "Stored evidence digest differs")
            result[row["id"]] = value
        return result

    def requirements(self) -> list:
        return [
            json.loads(row[0])
            for row in self.db.execute("SELECT content FROM requirements ORDER BY ordinal")
        ]

    def save(self):
        self.db.execute("UPDATE state SET content=?", (json_text(self.state),))
        self.db.commit()

    def checkpoint(self) -> dict:
        payload = {
            "schema": "lrta.evidence-checkpoint/v1",
            "task_id": self.task_id,
            "snapshot": self.meta["snapshot"],
            "input_digest": self.meta["input_digest"],
            "policy_digest": digest(self.meta["policy"]),
            "state": self.state,
            "requirements": self.requirements(),
            "evidence": [
                dict(row) for row in self.db.execute("SELECT id,digest FROM evidence ORDER BY id")
            ],
            "contexts": [
                dict(row) for row in self.db.execute("SELECT id,digest FROM contexts ORDER BY id")
            ],
            "graph_digest": digest(
                {
                    table: [
                        dict(row) for row in self.db.execute(f"SELECT * FROM {table} ORDER BY id")
                    ]
                    for table in ("nodes", "edges")
                }
            ),
        }
        key = digest(payload)
        path = self.root / "checkpoints" / (key + ".json")
        atomic_json(path, {**payload, "digest": key})
        atomic_json(self.root / "checkpoint.json", {"path": str(path), "digest": key})
        return {"checkpoint_path": str(path), "digest": key, "revision": self.state["revision"]}

    def context(self, context_id: str) -> dict:
        row = self.db.execute("SELECT * FROM contexts WHERE id=?", (context_id,)).fetchone()
        if row is None:
            raise AgentError("context_missing", "Context not retained in task")
        value = read_json(self.root / "contexts" / (context_id + ".json"))
        if digest(value) != row["digest"]:
            raise AgentError("artifact_changed", "Context artifact changed")
        return value


@measured("evidence.create")
def create(config, document: dict, task_id: str, reuse_export: Path | None = None) -> dict:
    validate(REQUEST, document)
    root = task_path(config, task_id)
    if root.exists():
        raise AgentError("task_exists", "Use next or restore; never overwrite an existing task")
    with Repository(config) as repo:
        imported = []
        if reuse_export:
            package = read_json(reuse_export / "evidence_package.json")
            if (
                package["snapshot"] != repo.snapshot
                or package["repo_id"] != config.repo_id
                or package["input_digest"] != digest(document)
            ):
                raise AgentError(
                    "source_import_mismatch",
                    "Reused sources must match this request and source version",
                )
            for item in read_json(reuse_export / "source_evidence.json"):
                actual = repo.read(
                    item["uid"],
                    item["start_line"],
                    item["end_line"] - item["start_line"] + 1,
                    max(64, len(item["text"])),
                    item["start_column"],
                )
                expected_id = (
                    "evidence:"
                    + digest(
                        [
                            repo.snapshot,
                            item["uid"],
                            item["start_line"],
                            item["start_column"],
                            item["text"],
                        ]
                    )[:24]
                )
                if (
                    not item["text"]
                    or item["snapshot"] != repo.snapshot
                    or item["evidence_id"] != expected_id
                    or item["path"] != actual["path"]
                    or item["file_sha256"] != actual["file_sha256"]
                    or not actual["text"].startswith(item["text"])
                    or item["end_line"] != item["start_line"] + len(item["text"].splitlines()) - 1
                ):
                    raise AgentError(
                        "source_import_mismatch",
                        "Saved source text or identity differs from source",
                    )
                imported.append(item)
        meta = {
            "schema": "lrta.evidence-task/v1",
            "task_id": task_id,
            "repo_id": config.repo_id,
            "snapshot": repo.snapshot,
            "build_target": config.build_target,
            "input_digest": digest(document),
            "policy": policy(config),
            "created_at": time.time(),
            "source_mode": repo.manifest["source_mode"],
            "scope": repo.manifest["scope"],
            "coverage": repo.manifest["coverage"],
            "manifest_sha256": file_hash(repo.root / "manifest.json"),
            "backend_identity": None,
            "reused_export": str(reuse_export) if reuse_export else None,
        }
        if config.retrieval_backend == "codesearch":
            from ..backends.codesearch import binding_for

            meta["backend_identity"] = digest(binding_for(repo)[1])
    stage = root.parent / (".create-" + uuid.uuid4().hex)
    stage.mkdir(parents=True)
    try:
        atomic_json(stage / "task.json", meta)
        atomic_json(stage / "input.json", document)
        db = connect(stage / "state.sqlite")
        try:
            db.executescript("""
                CREATE TABLE state(content TEXT NOT NULL);
                CREATE TABLE requirements(id TEXT PRIMARY KEY,ordinal INTEGER,content TEXT NOT NULL);
                CREATE TABLE evidence(id TEXT PRIMARY KEY,content TEXT NOT NULL,digest TEXT NOT NULL);
                CREATE TABLE contexts(id TEXT PRIMARY KEY,digest TEXT NOT NULL);
                CREATE TABLE edges(id TEXT PRIMARY KEY,content TEXT NOT NULL);
                CREATE TABLE nodes(id TEXT PRIMARY KEY,content TEXT NOT NULL);
                CREATE TABLE deliveries(id TEXT PRIMARY KEY,context_id TEXT,revision INTEGER,expires REAL,request_digest TEXT);
                CREATE TABLE receipts(id TEXT PRIMARY KEY,digest TEXT NOT NULL,content TEXT NOT NULL);
                CREATE TABLE events(id INTEGER PRIMARY KEY,time REAL,kind TEXT,data TEXT);
            """)
            state = {
                "meta_digest": digest(meta),
                "status": "active",
                "revision": 0,
                "rounds": 0,
                "generated_tokens": 0,
                "delivered_tokens": 0,
                "deliveries": 0,
                "no_progress": 0,
                "active_delivery": None,
                "context_id": None,
                "pending": {},
                "blocked_reason": None,
            }
            db.execute("INSERT INTO state VALUES(?)", (json_text(state),))
            for item in imported:
                db.execute(
                    "INSERT OR IGNORE INTO evidence VALUES(?,?,?)",
                    (item["evidence_id"], json_text(item), digest(item)),
                )
            for i, requirement in enumerate(document["requirements"]):
                value = {
                    **requirement,
                    "status": "missing_source",
                    "reason": "尚未取得证据",
                    "evidence_ids": [],
                }
                db.execute(
                    "INSERT INTO requirements VALUES(?,?,?)", (value["id"], i, json_text(value))
                )
            event(
                db, "created", {"snapshot": meta["snapshot"], "revalidated_imports": len(imported)}
            )
            db.commit()
        finally:
            db.close()
        os.rename(stage, root)
    except Exception:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    with Task(config, task_id) as task:
        _catalog(task)
        checkpoint = task.checkpoint()
    return {**meta, **checkpoint, "path": str(root), "next": "evidence next"}


def _case(task: Task, selected: list[str] | None = None) -> dict:
    reqs = task.requirements()
    if selected:
        reqs = [r for r in reqs if r["id"] in selected]
    else:
        reqs = [r for r in reqs if r["status"] not in ("supported", "not_applicable")] or reqs
    request = task.request
    return {
        "id": request["id"],
        "title": request["title"],
        "domain": request["domain"],
        "preconditions": request["preconditions"],
        "query_hints": request["query_hints"],
        "steps": [],
        "source": {},
        "ordinal": 0,
        "test_points": [
            {
                "id": r["id"],
                "description": r["description"],
                "expected": r["description"],
                "purpose": r["purpose"],
            }
            for r in reqs
        ],
    }


def _catalog(task: Task):
    atomic_json(
        task.root / "evidence_catalog.json",
        {
            "schema": "lrta.evidence-catalog/v1",
            "snapshot": task.meta["snapshot"],
            "items": [
                {k: v for k, v in item.items() if k != "text"} for item in task.evidence().values()
            ],
        },
    )


def _deliver(task: Task, packet: dict) -> dict:
    state = task.state
    delivery_id = "delivery-" + uuid.uuid4().hex[:20]
    root = task.root / "deliveries" / delivery_id
    request = {
        "schema": "lrta.evidence-delivery/v1",
        "task_id": task.task_id,
        "delivery_id": delivery_id,
        "snapshot": task.meta["snapshot"],
        "revision": state["revision"],
        "context_id": packet["context_id"],
        "result_schema": "lrta.evidence-feedback/v1",
        "context_path": str(task.root / "contexts" / (packet["context_id"] + ".json")),
        "input_path": str(task.root / "input.json"),
        "response_path": str(root / "response.json"),
        "requirements": task.requirements(),
        "lease_until": time.time() + task.config.lease_seconds,
    }
    atomic_json(root / "request.json", request)
    task.db.execute(
        "INSERT INTO deliveries VALUES(?,?,?,?,?)",
        (
            delivery_id,
            packet["context_id"],
            state["revision"],
            request["lease_until"],
            digest(request),
        ),
    )
    state["active_delivery"] = delivery_id
    state["deliveries"] += 1
    state["delivered_tokens"] += packet["budget"]["estimated_tokens"]
    event(
        task.db,
        "delivered",
        {
            "delivery_id": delivery_id,
            "context_id": packet["context_id"],
            "tokens_estimate": packet["budget"]["estimated_tokens"],
        },
    )
    task.save()
    task.checkpoint()
    return {**request, "request_path": str(root / "request.json")}


@measured("evidence.next")
def next_packet(config, task_id: str) -> dict:
    with file_lock(task_path(config, task_id) / "writer.lock"), Task(config, task_id) as task:
        task.assert_policy()
        state = task.state
        if state["status"] in ("completed", "blocked"):
            return {
                "task_id": task_id,
                "status": state["status"],
                "reason": state["blocked_reason"],
            }
        if state["status"] == "paused":
            raise AgentError("task_paused", "Resume the task first")
        if state["active_delivery"]:
            row = task.db.execute(
                "SELECT * FROM deliveries WHERE id=?", (state["active_delivery"],)
            ).fetchone()
            packet = task.context(row["context_id"])
            if row["expires"] > time.time():
                path = task.root / "deliveries" / row["id"] / "request.json"
                request = read_json(path)
                if digest(request) != row["request_digest"]:
                    raise AgentError("artifact_changed", "Delivery request changed")
                state["deliveries"] += 1
                state["delivered_tokens"] += packet["budget"]["estimated_tokens"]
                event(task.db, "redelivered", {"delivery_id": row["id"]})
                task.save()
                task.checkpoint()
                return {**request, "request_path": str(path), "reused_delivery": True}
            event(task.db, "lease_expired", {"delivery_id": row["id"]})
            return _deliver(task, packet)
        if state["pending"] is None and state["context_id"]:
            return _deliver(task, task.context(state["context_id"]))
        available = (
            config.max_total_context_tokens - state["generated_tokens"]
            if config.max_total_context_tokens
            else config.context_tokens
        )
        if (
            config.max_context_rounds and state["rounds"] >= config.max_context_rounds
        ) or available < 512:
            state.update(status="blocked", blocked_reason="context_budget_exhausted")
            task.save()
            task.checkpoint()
            return {"task_id": task_id, "status": "blocked", "reason": state["blocked_reason"]}
        trace = {}
        known = task.evidence()
        pending = dict(state["pending"] or {})
        if state.get("deferred_reads"):
            requested = [*pending.get("reads", []), *state["deferred_reads"]]
            pending["reads"] = list({json_text(row): row for row in requested}.values())
        with Repository(config, task.meta["snapshot"]) as repo, labels(round=state["rounds"] + 1):
            packet = collect(
                repo,
                _case(task, pending.get("gap_ids")),
                min(config.context_tokens, available),
                pending,
                previous={
                    "evidence_catalog": str(task.root / "evidence_catalog.json"),
                    "checkpoint": str(task.root / "checkpoint.json"),
                },
                known_evidence=known,
                trace=trace,
            )
        new_count = 0
        for item in packet["reads"]:
            if item["evidence_id"] not in known:
                new_count += 1
                task.db.execute(
                    "INSERT INTO evidence VALUES(?,?,?)",
                    (item["evidence_id"], json_text(item), digest(item)),
                )
                known[item["evidence_id"]] = item
        for edge in trace["graph"]["edges"]:
            task.db.execute(
                "INSERT OR IGNORE INTO edges VALUES(?,?)", (edge["id"], json_text(edge))
            )
        for node in trace["graph"]["nodes"]:
            task.db.execute(
                "INSERT OR IGNORE INTO nodes VALUES(?,?)", (node["uid"], json_text(node))
            )
        atomic_json(task.root / "contexts" / (packet["context_id"] + ".json"), packet)
        atomic_json(task.root / "navigation" / (packet["context_id"] + ".json"), trace)
        task.db.execute(
            "INSERT OR IGNORE INTO contexts VALUES(?,?)", (packet["context_id"], digest(packet))
        )
        state.update(
            context_id=packet["context_id"],
            pending=None,
            rounds=state["rounds"] + 1,
            generated_tokens=state["generated_tokens"] + packet["budget"]["estimated_tokens"],
            no_progress=0 if new_count else state["no_progress"] + 1,
            deferred_reads=trace.get("deferred_reads", []),
        )
        event(
            task.db,
            "context_collected",
            {
                "context_id": packet["context_id"],
                "new_evidence": new_count,
                "source_reads": len(packet["reads"]),
                "reused": len(packet["reused_evidence"]),
                "collected_edges": len(trace["graph"]["edges"]),
                "delivered_edges": len(packet["graph"]["edges"]),
            },
        )
        _catalog(task)
        return _deliver(task, packet)


@measured("evidence.submit")
def submit(config, task_id: str, response: dict) -> dict:
    validate(FEEDBACK, response)
    with file_lock(task_path(config, task_id) / "writer.lock"), Task(config, task_id) as task:
        task.assert_policy()
        state = task.state
        receipt = task.db.execute(
            "SELECT * FROM receipts WHERE id=?", (response["delivery_id"],)
        ).fetchone()
        if receipt:
            if receipt["digest"] != digest(response):
                raise AgentError("submission_conflict", "Different response for accepted delivery")
            return {**json.loads(receipt["content"]), "idempotent": True}
        if (
            response["task_id"] != task_id
            or state["status"] != "active"
            or response["delivery_id"] != state["active_delivery"]
        ):
            raise AgentError(
                "stale_delivery", "Feedback does not belong to the active task delivery"
            )
        delivery = task.db.execute(
            "SELECT * FROM deliveries WHERE id=?", (response["delivery_id"],)
        ).fetchone()
        if delivery["expires"] <= time.time():
            raise AgentError("expired_lease", "Reclaim the task before submitting")
        original = read_json(task.root / "deliveries" / delivery["id"] / "request.json")
        if digest(original) != delivery["request_digest"]:
            raise AgentError("artifact_changed", "Delivery request changed")
        task.context(delivery["context_id"])
        evidence = task.evidence()
        requirements = {item["id"]: item for item in task.requirements()}
        progress = False
        for update in response["updates"]:
            key = update["requirement_id"]
            if key not in requirements:
                raise AgentError("unknown_requirement", key)
            if not set(update["evidence_ids"]) <= evidence.keys():
                raise AgentError("unknown_evidence", "Evidence must belong to this task")
            if update["status"] == "supported" and not update["evidence_ids"]:
                raise AgentError(
                    "missing_evidence", "Supported requirements need persisted source evidence"
                )
            validate_checks(
                update.get("checks", []),
                evidence,
                update["evidence_ids"],
                required=config.require_source_checks and update["status"] == "supported",
            )
            if update["status"] == "not_applicable" and requirements[key]["required"]:
                raise AgentError("required_requirement", "Required behavior cannot be waived")
            progress |= (
                update["status"] == "supported" and requirements[key]["status"] != "supported"
            )
            requirements[key] = {
                **requirements[key],
                **{k: v for k, v in update.items() if k != "requirement_id"},
            }
        missing = [
            r["id"]
            for r in requirements.values()
            if r["status"] not in ("supported", "not_applicable")
        ]
        if response["outcome"] == "sufficient" and missing:
            raise AgentError("incomplete_evidence", "Required gaps remain", requirement_ids=missing)
        if response["outcome"] == "expand":
            exploration = response["exploration"]
            if not any(exploration.get(key) for key in ("queries", "reads", "seeds")):
                raise AgentError(
                    "empty_exploration", "Expansion needs a query, source window or graph seed"
                )
            if (
                state["no_progress"] >= config.max_no_progress_rounds
                and not progress
                and _repeated_exploration(task, exploration)
            ):
                raise AgentError(
                    "no_context_progress",
                    "Submit partial evidence or resolve an existing requirement; lease remains active",
                )
            with Repository(config, task.meta["snapshot"]) as repo:
                for entity_id in exploration.get("seeds", []):
                    repo.entity(entity_id)
                # Validate the source window before accepting work that cannot be executed.
                for spec in exploration.get("reads", []):
                    repo.read(
                        spec["uid"],
                        spec.get("start_line"),
                        max_lines=1,
                        max_chars=64,
                        start_column=spec.get("start_column"),
                    )
        elif response["exploration"]:
            raise AgentError(
                "invalid_evidence_contract", "Final feedback cannot request more exploration"
            )
        for key, value in requirements.items():
            task.db.execute("UPDATE requirements SET content=? WHERE id=?", (json_text(value), key))
        state.update(
            revision=state["revision"] + 1,
            active_delivery=None,
            pending=response["exploration"] if response["outcome"] == "expand" else None,
            status="active" if response["outcome"] == "expand" else "completed",
        )
        if progress:
            state["no_progress"] = 0
        result = {
            "accepted": True,
            "task_id": task_id,
            "revision": state["revision"],
            "outcome": response["outcome"],
            "remaining_requirements": missing,
        }
        task.db.execute(
            "INSERT INTO receipts VALUES(?,?,?)",
            (response["delivery_id"], digest(response), json_text(result)),
        )
        event(task.db, "feedback_accepted", {"response": response, "result": result})
        task.save()
        task.checkpoint()
        return result


def _repeated_exploration(task, exploration):
    for row in task.db.execute(
        "SELECT kind,data FROM events WHERE kind IN ('feedback_accepted','gap_reopened') ORDER BY id DESC LIMIT 20"
    ):
        payload = json.loads(row["data"])
        previous = (payload["response"] if row["kind"] == "feedback_accepted" else payload).get(
            "exploration", {}
        )
        if previous == exploration:
            return True
    return False


@measured("evidence.expand")
def expand(config, task_id: str, request: dict) -> dict:
    """Reopen named gaps without losing saved sources or changing test semantics."""
    validate(EXPANSION, request)
    exploration = request["exploration"]
    if not any(exploration.get(key) for key in ("queries", "reads", "seeds")):
        raise AgentError(
            "empty_exploration", "Specify a missing source window, query or graph seed"
        )
    with file_lock(task_path(config, task_id) / "writer.lock"), Task(config, task_id) as task:
        task.assert_policy()
        requirements = {item["id"]: item for item in task.requirements()}
        if not set(request["requirement_ids"]) <= requirements.keys():
            raise AgentError("unknown_requirement", "Expansion must name existing requirements")
        if task.state["status"] == "paused":
            raise AgentError("task_paused", "Resume the task first")
        if task.state["no_progress"] >= config.max_no_progress_rounds and _repeated_exploration(
            task, exploration
        ):
            raise AgentError(
                "no_context_progress", "Repeated exploration has no new sources; select a new gap"
            )
        if exploration.get("gap_ids") and set(exploration["gap_ids"]) != set(
            request["requirement_ids"]
        ):
            raise AgentError(
                "invalid_evidence_contract", "Expansion gap IDs must match reopened requirements"
            )
        with Repository(config, task.meta["snapshot"]) as repo:
            for uid in exploration.get("seeds", []):
                repo.entity(uid)
            for spec in exploration.get("reads", []):
                repo.read(
                    spec["uid"],
                    spec.get("start_line"),
                    max_lines=1,
                    max_chars=64,
                    start_column=spec.get("start_column"),
                )
        for key in request["requirement_ids"]:
            value = {
                **requirements[key],
                "status": "missing_source",
                "reason": request["reason"],
                "checks": [],
            }
            task.db.execute("UPDATE requirements SET content=? WHERE id=?", (json_text(value), key))
        task.state.update(
            status="active",
            blocked_reason=None,
            active_delivery=None,
            revision=task.state["revision"] + 1,
            pending={**exploration, "gap_ids": request["requirement_ids"]},
        )
        event(task.db, "gap_reopened", request)
        task.save()
        task.checkpoint()
        return {
            "task_id": task_id,
            "status": "active",
            "requirement_ids": request["requirement_ids"],
            "next": "evidence next",
        }


@measured("evidence.checkpoint")
def checkpoint(config, task_id: str) -> dict:
    with file_lock(task_path(config, task_id) / "writer.lock"), Task(config, task_id) as task:
        task.evidence()
        return task.checkpoint()


@measured("context.restore")
def restore(config, task_id: str, evidence_ids: list[str] | None = None) -> dict:
    with file_lock(task_path(config, task_id) / "writer.lock"), Task(config, task_id) as task:
        task.assert_policy()
        pointer = read_json(task.root / "checkpoint.json")
        saved = read_json(Path(pointer["path"]))
        key = saved.pop("digest")
        if (
            key != pointer["digest"]
            or digest(saved) != key
            or saved["state"] != task.state
            or saved["requirements"] != task.requirements()
        ):
            raise AgentError(
                "checkpoint_mismatch",
                "Checkpoint and committed task state disagree; no rollback performed",
            )
        known = task.evidence()
        if saved["evidence"] != [
            dict(r) for r in task.db.execute("SELECT id,digest FROM evidence ORDER BY id")
        ]:
            raise AgentError("checkpoint_mismatch", "Evidence catalog differs from checkpoint")
        if (
            saved["snapshot"] != task.meta["snapshot"]
            or saved["input_digest"] != task.meta["input_digest"]
            or saved["policy_digest"] != digest(task.meta["policy"])
            or saved["contexts"]
            != [dict(r) for r in task.db.execute("SELECT id,digest FROM contexts ORDER BY id")]
            or saved["graph_digest"]
            != digest(
                {
                    table: [
                        dict(row) for row in task.db.execute(f"SELECT * FROM {table} ORDER BY id")
                    ]
                    for table in ("nodes", "edges")
                }
            )
        ):
            raise AgentError(
                "checkpoint_mismatch", "Snapshot, context or graph differs from checkpoint"
            )
        if task.state["status"] in ("completed", "blocked"):
            return {"task_id": task_id, "status": task.state["status"], "checkpoint_verified": True}
        if task.state["status"] == "paused":
            return {
                "task_id": task_id,
                "status": "paused",
                "checkpoint_verified": True,
                "next": "evidence resume",
            }
        if not task.state["context_id"] or task.state["pending"] is not None:
            return {"task_id": task_id, "status": task.state["status"], "next": "evidence next"}
        packet = task.context(task.state["context_id"])
        if evidence_ids:
            if (
                len(evidence_ids) > config.context_max_reads
                or not set(evidence_ids) <= known.keys()
            ):
                raise AgentError(
                    "invalid_recovery", "Unknown evidence or source window budget exceeded"
                )
            packet = {
                **packet,
                "reads": [known[key] for key in dict.fromkeys(evidence_ids)],
                "reused_evidence": [],
                "recovery": {
                    "from": "persisted_snapshot_evidence",
                    "live_source_revalidated": False,
                },
            }
            packet.pop("context_id", None)
            packet["context_id"] = digest(packet)[:24]
            for _ in range(3):
                packet["budget"]["estimated_tokens"] = estimated_tokens(packet)
            if estimated_tokens(packet) > config.context_tokens:
                raise AgentError(
                    "context_budget", "Selected recovery evidence exceeds working-set budget"
                )
            if (
                config.max_total_context_tokens
                and task.state["generated_tokens"] + packet["budget"]["estimated_tokens"]
                > config.max_total_context_tokens
            ):
                raise AgentError(
                    "context_budget", "Recovery packet exceeds cumulative generation budget"
                )
            atomic_json(task.root / "contexts" / (packet["context_id"] + ".json"), packet)
            task.db.execute(
                "INSERT OR IGNORE INTO contexts VALUES(?,?)", (packet["context_id"], digest(packet))
            )
            task.state["generated_tokens"] += packet["budget"]["estimated_tokens"]
            task.state["context_id"] = packet["context_id"]
        task.state.update(active_delivery=None, status="active")
        event(task.db, "restored", {"checkpoint": key, "selected_evidence": evidence_ids or []})
        return _deliver(task, packet)


def set_state(config, task_id: str, action: str) -> dict:
    with file_lock(task_path(config, task_id) / "writer.lock"), Task(config, task_id) as task:
        if action not in ("pause", "resume") or task.state["status"] in ("completed", "blocked"):
            raise AgentError("invalid_task_state", "Cannot change this task state")
        task.state.update(status="paused" if action == "pause" else "active", active_delivery=None)
        event(task.db, action, {})
        task.save()
        task.checkpoint()
        return {"task_id": task_id, "status": task.state["status"]}


@measured("evidence.status_export")
def status(config, task_id: str, export: bool = False) -> dict:
    with file_lock(task_path(config, task_id) / "writer.lock"), Task(config, task_id) as task:
        evidence = task.evidence()
        reqs = task.requirements()
        missing = [r for r in reqs if r["status"] not in ("supported", "not_applicable")]
        events = list(task.db.execute("SELECT time,kind,data FROM events ORDER BY id"))
        result = {
            "schema": "lrta.evidence-package/v1",
            "task_id": task_id,
            "snapshot": task.meta["snapshot"],
            "repo_id": task.meta["repo_id"],
            "build_target": task.meta["build_target"],
            "coverage": task.meta["coverage"],
            "scope": task.meta["scope"],
            "source_mode": task.meta["source_mode"],
            "backend": task.meta["policy"]["retrieval_backend"],
            "backend_identity": task.meta["backend_identity"],
            "input_digest": task.meta["input_digest"],
            "status": task.state["status"],
            "coverage_status": "sufficient"
            if not missing and task.state["status"] == "completed"
            else "partial",
            "requirements": reqs,
            "evidence_count": len(evidence),
            "evidence_catalog_path": str(task.root / "evidence_catalog.json"),
            "graph_edges": task.db.execute("SELECT count(*) FROM edges").fetchone()[0],
            "metrics": {
                **{
                    k: task.state[k]
                    for k in (
                        "rounds",
                        "generated_tokens",
                        "delivered_tokens",
                        "deliveries",
                        "no_progress",
                    )
                },
                "wall_seconds": round(
                    (events[-1]["time"] if events else time.time()) - task.meta["created_at"], 3
                ),
                "actual_model_usage": {"status": "unavailable", "tokens": None},
            },
            "semantic_correctness_verified": False,
            "runtime_behavior_verified": False,
            "blocked_reason": task.state["blocked_reason"],
            "navigation_path": str(task.root / "navigation"),
            "context_path": str(task.root / "contexts" / (task.state["context_id"] + ".json"))
            if task.state["context_id"]
            else None,
            "token_scope": "context_packets_only_excludes_request_envelope_host_prompts_and_exports",
            "note": "A2H consumes source evidence and unresolved requirements; this layer does not modify test cases.",
        }
        if export:
            root = task.root / "export"
            atomic_json(root / "evidence_package.json", result)
            atomic_json(root / "source_evidence.json", list(evidence.values()))
            atomic_json(
                root / "local_graph.json",
                {
                    "snapshot": task.meta["snapshot"],
                    **{
                        table: [
                            json.loads(r[0])
                            for r in task.db.execute(f"SELECT content FROM {table} ORDER BY id")
                        ]
                        for table in ("nodes", "edges")
                    },
                },
            )
            result["export_path"] = str(root)
        return result


def evidence(config, task_id: str, evidence_id: str | None = None) -> dict:
    with Task(config, task_id) as task:
        known = task.evidence()
        if evidence_id:
            if evidence_id not in known:
                raise AgentError("unknown_evidence", evidence_id)
            return known[evidence_id]
        return {
            "task_id": task_id,
            "snapshot": task.meta["snapshot"],
            "evidence": [
                {key: value for key, value in item.items() if key != "text"}
                for item in known.values()
            ],
        }
