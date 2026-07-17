from datetime import datetime
from pathlib import Path
import sys


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from models.models import CodingAgentType, Pipeline, TaskExecution
from routes.tasks import (
    _encode_vibe_directory,
    _normalize_vibe_session,
    _select_vibe_session_task_id,
    _session_matches_task,
)


def _task(task_id: str, target_path: str) -> TaskExecution:
    return TaskExecution(
        id=task_id,
        scenario_id="full-migration-android-to-kmp",
        scenario_name="Android to KMP",
        pipeline=Pipeline(nodes=[]),
        android_project_path="/workspace/android",
        target_project_path=target_path,
        coding_agent_type=CodingAgentType.OPENCODE,
        created_at=datetime(2026, 7, 17),
    )


def test_session_matches_task_id_nested_in_agent_workspace():
    task = _task("task-a77bb877", "/workspace/target")
    session = {
        "directory": (
            "/workspace/runs/task-a77bb877/target/kmp-shell/"
            "test_pipeline_outputs/task-a77bb877/agent_workspace"
        )
    }

    assert _session_matches_task(session, task)


def test_session_matches_task_target_subdirectory():
    task = _task("task-12345678", "/workspace/target")

    assert _session_matches_task(
        {"directory": "/workspace/target/test_pipeline_outputs/task-12345678/agent_workspace"},
        task,
    )
    assert not _session_matches_task({"directory": "/workspace/unrelated"}, task)


def test_generic_parent_directory_does_not_match_nested_task():
    task = _task("task-12345678", "/workspace/project/task-output")

    assert not _session_matches_task({"directory": "/workspace/project"}, task)


def test_embedded_task_id_prevents_shared_target_cross_match():
    task = _task("task-current", "/workspace/shared-target")

    assert not _session_matches_task(
        {
            "directory": (
                "/workspace/shared-target/test_pipeline_outputs/"
                "task-different/agent_workspace"
            )
        },
        task,
    )


def test_shared_target_session_is_not_repeated_across_tasks():
    first = _task("task-first", "/workspace/shared-target")
    second = _task("task-second", "/workspace/shared-target")

    assert _select_vibe_session_task_id(
        {"directory": "/workspace/shared-target"},
        [first, second],
    ) is None
    assert _select_vibe_session_task_id(
        {
            "directory": (
                "/workspace/shared-target/test_pipeline_outputs/"
                "task-second/agent_workspace"
            )
        },
        [first, second],
    ) == second.id


def test_normalized_session_contains_restorable_web_path():
    session = {
        "id": "ses_example",
        "slug": "quiet-moon",
        "title": "Migration validation",
        "directory": "/workspace/目标 project",
        "agent": "build",
        "model": {"id": "glm-5.2"},
        "time": {"created": 1000, "updated": 2000},
    }

    normalized = _normalize_vibe_session(session)

    assert normalized is not None
    assert normalized["web_path"] == (
        f"/{_encode_vibe_directory(session['directory'])}/session/ses_example"
    )
    assert "=" not in normalized["web_path"]
    assert normalized["model"] == "glm-5.2"
