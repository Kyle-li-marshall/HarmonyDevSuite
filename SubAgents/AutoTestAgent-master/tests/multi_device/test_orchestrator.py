"""多设备编排循环闭环测试。

用真实 AutoTestBackend.check_result 解析伪报告（agent.log + screenPath），
伪 execute_segment 按脚本产出 PASS/FAIL，伪 run_planner_cli 复用真实
merge/save 逻辑，验证：

- 初始拆分 → 段执行 → 截图回传记录 → Planner 调整 → 终局判定的完整闭环
- 段失败即整条 FAIL（不再调用 Planner）
- Planner 失败、超时预算、防御性分支
"""

import json
import os
import subprocess
import sys

import pytest

AUTOTEST_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, AUTOTEST_ROOT)

import batch as batch_module  # noqa: E402
from AutoTest.multi_device import orchestrator  # noqa: E402
from AutoTest.multi_device.orchestrator import execute_multi_device_case  # noqa: E402
from AutoTest.multi_device.plan import load_plan, merge_planner_decision, save_plan  # noqa: E402

DEVICES = ["sn-aaa", "sn-bbb"]
CASE = {
    "case_name": "双端通话测试",
    "test_steps": "用户A拨打用户B，B接听后通话10秒，A挂断并确认通话记录",
    "app_package": "com.demo.call",
}


def write_shot(path: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"fake-jpeg")


def make_backend(monkeypatch, segment_results):
    """真实 AutoTestBackend + 伪 execute_segment（按序产出 PASS/FAIL 报告）。"""
    original_path = os.environ.get("PYTHONPATH")
    backend = batch_module.AutoTestBackend(
        base_dir=AUTOTEST_ROOT, config="", device="", ip="127.0.0.1", port=8710
    )
    if original_path is None:
        monkeypatch.delenv("PYTHONPATH", raising=False)
    else:
        monkeypatch.setenv("PYTHONPATH", original_path)

    script = list(segment_results)
    calls = []

    def fake_execute_segment(steps, report_dir, app_package, device, timeout, task_name="", task_timeout=None):
        calls.append(
            {"steps": steps, "device": device, "report_dir": report_dir, "task_name": task_name,
             "task_timeout": task_timeout}
        )
        result = script.pop(0) if script else "PASS"
        if isinstance(result, Exception):
            raise result
        write_shot(os.path.join(report_dir, "screenPath", "final.jpeg"))
        log = "任务结果: 通过\n" if result == "PASS" else "任务结果: 不通过\n原因: 模拟失败\n"
        with open(os.path.join(report_dir, "agent.log"), "w", encoding="utf-8") as f:
            f.write(log)
        return subprocess.CompletedProcess(args=[], returncode=0 if result == "PASS" else 1)

    monkeypatch.setattr(backend, "execute_segment", fake_execute_segment)
    return backend, calls


def make_fake_planner(monkeypatch, script):
    """伪 Planner CLI：按脚本返回决策（复用真实 merge/save）或失败标记。"""
    calls = []
    remaining = list(script)

    def fake_run_planner_cli(base_dir, plan_path, config, timeout):
        calls.append(plan_path)
        item = remaining.pop(0) if remaining else "FAIL"
        if item == "FAIL":
            return False, "总体 Planner 退出码 1（详见 planner-rounds/）"
        plan = load_plan(plan_path)
        if item == "EMPTY_PENDING":
            plan.pending = []
            save_plan(plan, plan_path)
            return True, ""
        merge_planner_decision(plan, item)
        save_plan(plan, plan_path)
        return True, ""

    monkeypatch.setattr(orchestrator, "run_planner_cli", fake_run_planner_cli)
    return calls


def split_a_b():
    return {
        "action": "continue",
        "pending": [
            {"device": "sn-aaa", "steps": "打开通话应用，拨打用户B，确认进入呼叫中"},
            {"device": "sn-bbb", "steps": "查看来电界面，接听并确认通话建立"},
        ],
    }


def conclude(status="PASS", reason="双端通话建立并正常结束，验证通过"):
    return {"action": "conclude", "conclusion": {"status": status, "reason": reason}}


def run_case(tmp_path, monkeypatch, planner_script, segment_results, case_timeout=1800):
    backend, seg_calls = make_backend(monkeypatch, segment_results)
    planner_calls = make_fake_planner(monkeypatch, planner_script)
    result = execute_multi_device_case(
        backend,
        case_name=CASE["case_name"],
        test_steps=CASE["test_steps"],
        app_package=CASE["app_package"],
        case_report_dir=str(tmp_path),
        devices=DEVICES,
        case_timeout=case_timeout,
    )
    return result, seg_calls, planner_calls


class TestClosedLoop:
    def test_full_success_flow(self, tmp_path, monkeypatch):
        result, seg_calls, planner_calls = run_case(
            tmp_path,
            monkeypatch,
            planner_script=[split_a_b(), keep_b(), conclude()],
            segment_results=["PASS", "PASS"],
        )
        assert result.status == "PASS"
        assert "Planner 终局" in result.reason

        # 段执行顺序与设备绑定
        assert [c["device"] for c in seg_calls] == ["sn-aaa", "sn-bbb"]
        assert seg_calls[0]["task_name"].startswith(CASE["case_name"])
        assert "seg-001" in seg_calls[0]["task_name"]
        # main.py 内部优雅超时 = 剩余预算 - 收尾余量（先于外层 subprocess 硬杀）；
        # 剩余预算随时间小幅流逝，用范围断言
        expected_max = 1800 - orchestrator.TASK_TIMEOUT_GRACE
        assert expected_max - 5 <= seg_calls[0]["task_timeout"] <= expected_max

        # Planner 共调用 3 次：初始拆分 + 每段成功后
        assert len(planner_calls) == 3

        # plan.json 终态
        plan = load_plan(result.plan_path)
        assert plan.conclusion is not None and plan.conclusion.status == "PASS"
        assert [s.id for s in plan.executed] == ["seg-001", "seg-002"]
        assert plan.pending == []
        # 末态截图已记录
        for seg in plan.executed:
            assert seg.attempts[0].final_screenshot.endswith(".jpeg")
            assert seg.attempts[0].screenshot_count == 1

    def test_planner_inserts_corrective_segment(self, tmp_path, monkeypatch):
        # 初始 1 段；成功后 Planner 观察末态截图，插入修正段并重排剩余计划
        corrective = {
            "action": "continue",
            "pending": [
                {"device": "sn-aaa", "steps": "截图显示仍在拨号盘，重新拨打并确认呼出"},
                {"device": "sn-bbb", "steps": "查看来电界面，接听并确认通话建立"},
            ],
        }
        result, seg_calls, planner_calls = run_case(
            tmp_path,
            monkeypatch,
            planner_script=[split_a_b_single(), corrective, keep_b(), conclude()],
            segment_results=["PASS", "PASS", "PASS"],
        )
        assert result.status == "PASS"
        assert [c["device"] for c in seg_calls] == ["sn-aaa", "sn-aaa", "sn-bbb"]
        plan = load_plan(result.plan_path)
        assert [s.id for s in plan.executed] == ["seg-001", "seg-002", "seg-003"]
        assert "重新拨打" in plan.executed[1].steps

    def test_segment_fail_fails_case_without_planner_remediation(self, tmp_path, monkeypatch):
        result, seg_calls, planner_calls = run_case(
            tmp_path,
            monkeypatch,
            planner_script=[split_a_b()],
            segment_results=["FAIL"],
        )
        assert result.status == "FAIL"
        assert "seg-001" in result.reason and "sn-aaa" in result.reason
        # 段失败后不再调用 Planner（整条 FAIL，不做补救）
        assert len(planner_calls) == 1
        plan = load_plan(result.plan_path)
        assert plan.conclusion is None
        assert len(plan.executed) == 1
        assert plan.executed[0].status == "failed"
        # 失败段剩余 pending 保留在计划中，证据可供归因
        assert len(plan.pending) == 1

    def test_segment_timeout_fails_case(self, tmp_path, monkeypatch):
        result, seg_calls, _ = run_case(
            tmp_path,
            monkeypatch,
            planner_script=[split_a_b()],
            segment_results=[subprocess.TimeoutExpired(cmd="main.py", timeout=100)],
        )
        assert result.status == "FAIL"
        assert "超时" in result.reason

    def test_planner_conclude_fail_midway(self, tmp_path, monkeypatch):
        result, _, _ = run_case(
            tmp_path,
            monkeypatch,
            planner_script=[split_a_b_single(), conclude(status="FAIL", reason="截图显示呼叫未接通，客观无法继续")],
            segment_results=["PASS"],
        )
        assert result.status == "FAIL"
        assert "呼叫未接通" in result.reason


class TestFailurePaths:
    def test_initial_planner_failure(self, tmp_path, monkeypatch):
        result, seg_calls, _ = run_case(
            tmp_path, monkeypatch, planner_script=["FAIL"], segment_results=[]
        )
        assert result.status == "FAIL"
        assert "初始规划失败" in result.reason
        assert seg_calls == []

    def test_planner_failure_after_segment(self, tmp_path, monkeypatch):
        result, _, _ = run_case(
            tmp_path,
            monkeypatch,
            planner_script=[split_a_b_single(), "FAIL"],
            segment_results=["PASS"],
        )
        assert result.status == "FAIL"
        assert "段 seg-001 后规划失败" in result.reason

    def test_empty_pending_without_conclusion_is_defensive_fail(self, tmp_path, monkeypatch):
        result, _, _ = run_case(
            tmp_path,
            monkeypatch,
            planner_script=["EMPTY_PENDING"],
            segment_results=[],
        )
        assert result.status == "FAIL"
        assert "无待执行段且无终局结论" in result.reason

    def test_zero_budget_times_out(self, tmp_path, monkeypatch):
        result, seg_calls, _ = run_case(
            tmp_path, monkeypatch, planner_script=[split_a_b()], segment_results=[], case_timeout=0
        )
        assert result.status == "FAIL"
        assert "预算耗尽" in result.reason
        assert seg_calls == []


def split_a_b_single():
    return {
        "action": "continue",
        "pending": [
            {"device": "sn-aaa", "steps": "打开通话应用，拨打用户B，确认进入呼叫中"},
        ],
    }


def keep_b():
    return {
        "action": "continue",
        "pending": [
            {"device": "sn-bbb", "steps": "查看来电界面，接听并确认通话建立"},
        ],
    }
