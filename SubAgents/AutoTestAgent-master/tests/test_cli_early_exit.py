from types import SimpleNamespace
from unittest.mock import MagicMock, call

import main


async def test_hdc_initialization_failure_generates_report(tmp_path, monkeypatch):
    report = MagicMock()
    monkeypatch.setattr(main, "load_tools_from_directory", MagicMock())
    monkeypatch.setattr(main, "SkillManager", MagicMock())
    monkeypatch.setattr(main, "ReportGenerator", MagicMock(return_value=report))

    def broken_device(*args, **kwargs):
        raise RuntimeError("hdc unavailable")

    monkeypatch.setattr(main, "HDCDevice", broken_device)
    args = SimpleNamespace(
        task="打开设置",
        task_name="设置冒烟",
        report_dir=str(tmp_path / "report"),
        device="device-1",
        ip="127.0.0.1",
        port=8710,
    )

    result = await main.decision_cli(args, MagicMock())

    assert result.startswith("Error: 任务结果: 不通过")
    assert "hdc unavailable" in result
    assert report.mock_calls == [
        call.task_start(),
        call.task_end(task_result=result),
    ]
