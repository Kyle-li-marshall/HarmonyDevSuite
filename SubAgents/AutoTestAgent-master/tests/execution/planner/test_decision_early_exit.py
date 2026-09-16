from unittest.mock import MagicMock, call

from AutoTest.execution.planner import decision as decision_module
from AutoTest.execution.planner.decision import decision


async def test_planner_initialization_failure_generates_report(monkeypatch):
    report = MagicMock()
    device = MagicMock()

    def broken_planner(*args, **kwargs):
        raise RuntimeError("model unavailable")

    monkeypatch.setattr(decision_module, "create_planner_agent", broken_planner)

    result = await decision("任务", MagicMock(), report, device)

    assert result.startswith("Error: 任务结果: 不通过")
    assert "model unavailable" in result
    assert report.mock_calls == [
        call.task_start(),
        call.task_end(task_result=result),
    ]
