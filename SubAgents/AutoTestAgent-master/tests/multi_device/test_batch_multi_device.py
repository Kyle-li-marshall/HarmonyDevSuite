"""batch.py 多设备胶水层集成测试。

验证：
- ``--devices`` 多台时走多设备编排，result_data 携带 devices/plan_path
- 多设备强制关闭 playback、清空 backend.device
- devices 为空/单台时保持单设备路径完全不变
"""

import json
import os
import subprocess
import sys

import pytest

AUTOTEST_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, AUTOTEST_ROOT)

import batch as batch_module  # noqa: E402
from AutoTest.multi_device.orchestrator import MultiDeviceCaseResult  # noqa: E402


@pytest.fixture
def one_case_jsonl(tmp_path):
    path = tmp_path / "testcases.jsonl"
    case = {
        "uuid": "u1",
        "spec": "通话",
        "case_name": "双端通话",
        "test_steps": "用户A拨打用户B，B接听后通话10秒",
        "app_package": "com.demo.call",
    }
    path.write_text(json.dumps(case, ensure_ascii=False) + "\n", encoding="utf-8")
    return str(path)


def run_execute_batch(tmp_path, testcases, **kwargs):
    return batch_module.execute_batch(
        task_dir=str(tmp_path / "task"),
        testcases=testcases,
        category="cat",
        work_dir=AUTOTEST_ROOT,
        **kwargs,
    )


def read_result_row(tmp_path):
    jsonl = tmp_path / "task" / "task_results.jsonl"
    lines = jsonl.read_text(encoding="utf-8").strip().split("\n")
    assert len(lines) == 1
    return json.loads(lines[0])


class TestExecuteSegmentCommand:
    """AutoTestBackend.execute_segment 命令构建（--task-timeout 等参数）。"""

    def _build_cmd(self, monkeypatch, **kwargs):
        captured = {}

        def fake_run(cmd, **run_kwargs):
            captured["cmd"] = cmd
            captured["run_kwargs"] = run_kwargs
            return subprocess.CompletedProcess(args=cmd, returncode=0)

        backend = batch_module.AutoTestBackend(
            base_dir=AUTOTEST_ROOT, config="cfg.yaml", device="", ip="127.0.0.1", port=8710
        )
        monkeypatch.setattr(batch_module.subprocess, "run", fake_run)
        defaults = dict(
            test_steps="打开与陈程02（用户B）的单聊",
            report_dir="reports/seg-001",
            app_package="com.demo.call",
            device="sn-aaa",
            timeout=3600,
        )
        defaults.update(kwargs)
        backend.execute_segment(**defaults)
        return captured

    def test_task_timeout_passed_through(self, monkeypatch):
        captured = self._build_cmd(monkeypatch, task_name="case - seg-001", task_timeout=3570)
        cmd = captured["cmd"]
        assert cmd[cmd.index("--task-timeout") + 1] == "3570"
        assert cmd[cmd.index("--task-name") + 1] == "case - seg-001"
        assert cmd[cmd.index("--device") + 1] == "sn-aaa"
        # 多设备段禁用回放
        assert "--playback" not in cmd and "--memory-dir" not in cmd

    def test_task_timeout_omitted_when_absent(self, monkeypatch):
        captured = self._build_cmd(monkeypatch)
        assert "--task-timeout" not in captured["cmd"]

    def test_subprocess_timeout_applied(self, monkeypatch):
        captured = self._build_cmd(monkeypatch, timeout=1200)
        assert captured["run_kwargs"]["timeout"] == 1200


class TestMultiDeviceGlue:
    def test_multi_device_invokes_orchestrator_and_records_fields(self, tmp_path, monkeypatch, one_case_jsonl):
        captured = {}

        def fake_md(backend, case_name, test_steps, app_package, case_report_dir, devices, case_timeout):
            captured.update(
                backend=backend,
                case_name=case_name,
                test_steps=test_steps,
                app_package=app_package,
                case_report_dir=case_report_dir,
                devices=devices,
                case_timeout=case_timeout,
            )
            return MultiDeviceCaseResult(
                status="PASS",
                reason="[Planner 终局] 双端通话验证通过",
                plan_path=os.path.join(case_report_dir, "plan.json"),
            )

        monkeypatch.setattr(batch_module, "execute_multi_device_case", fake_md)
        summary = run_execute_batch(tmp_path, one_case_jsonl, devices=["sn-aaa", "sn-bbb"])

        assert summary["total_cases"] == 1
        assert summary["pass_count"] == 1
        assert captured["devices"] == ["sn-aaa", "sn-bbb"]
        assert captured["case_name"] == "双端通话"
        assert captured["app_package"] == "com.demo.call"
        assert captured["case_timeout"] == batch_module.CASE_TIMEOUT
        # 编排获得的报告目录在任务目录下
        assert "task" in captured["case_report_dir"].replace("\\", "/")

        row = read_result_row(tmp_path)
        assert row["status"] == "PASS"
        assert row["devices"] == "sn-aaa,sn-bbb"
        assert row["plan_path"].endswith("plan.json")
        assert "[Planner 终局]" in row["reason"]

    def test_multi_device_forces_playback_off(self, tmp_path, monkeypatch, one_case_jsonl, capsys):
        captured = {}

        def fake_md(backend, case_name, test_steps, app_package, case_report_dir, devices, case_timeout):
            captured["backend"] = backend
            return MultiDeviceCaseResult(status="FAIL", reason="x", plan_path="p")

        monkeypatch.setattr(batch_module, "execute_multi_device_case", fake_md)
        run_execute_batch(tmp_path, one_case_jsonl, playback=True, memory_dir="mem", devices=["a", "b"])

        out = capsys.readouterr().out
        assert "不支持记忆回放" in out
        assert captured["backend"].playback is False
        assert captured["backend"].device == ""

    def test_single_device_path_unchanged(self, tmp_path, monkeypatch, one_case_jsonl):
        def fail_md(*args, **kwargs):
            raise AssertionError("单设备路径不应进入多设备编排")

        monkeypatch.setattr(batch_module, "execute_multi_device_case", fail_md)

        calls = []

        def fake_execute_case(self, test_steps, report_dir, app_package=""):
            calls.append((test_steps, report_dir))
            os.makedirs(report_dir, exist_ok=True)
            with open(os.path.join(report_dir, "agent.log"), "w", encoding="utf-8") as f:
                f.write("任务结果: 通过\n")
            return subprocess.CompletedProcess(args=[], returncode=0)

        monkeypatch.setattr(batch_module.AutoTestBackend, "execute_case", fake_execute_case)
        summary = run_execute_batch(tmp_path, one_case_jsonl, device="sn-aaa", devices=[])

        assert summary["pass_count"] == 1
        assert len(calls) == 1
        row = read_result_row(tmp_path)
        assert "devices" not in row
        assert "plan_path" not in row
        assert row["status"] == "PASS"

    def test_devices_list_dedupes_and_strips(self, tmp_path, monkeypatch, one_case_jsonl):
        # 模拟 CLI 层逗号分割后的列表含空白项（main() 中 split 逻辑）
        devices = [d for d in " sn-aaa , ,sn-bbb ,".split(",") if d.strip()]
        assert devices == [" sn-aaa ", "sn-bbb "]

        def fake_md(backend, case_name, test_steps, app_package, case_report_dir, devices, case_timeout):
            assert devices == ["sn-aaa", "sn-bbb"]  # execute_batch 内部再清洗
            return MultiDeviceCaseResult(status="PASS", reason="ok", plan_path="p")

        monkeypatch.setattr(batch_module, "execute_multi_device_case", fake_md)
        summary = run_execute_batch(tmp_path, one_case_jsonl, devices=devices)
        assert summary["pass_count"] == 1
