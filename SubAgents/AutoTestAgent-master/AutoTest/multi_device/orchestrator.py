"""多设备用例编排循环：总体 Planner + 段执行 + 截图回传的闭环。

由 batch.py 在 ``--devices`` 传入多台设备时按用例调用。流程：

1. 创建初始 plan.json（无分段、无结论）；
2. 拉起总体 Planner 子进程做初始拆分；
3. 循环：取 pending 首段 → main.py 单设备执行（plan+Executor）→
   记录结果与末态截图 → 段失败则整条 FAIL / 成功则拉起 Planner 重写
   剩余计划或给出终局判定；
4. 整条用例受 case_timeout 预算约束（默认沿用 batch.py 的 CASE_TIMEOUT）。
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime

from AutoTest.common.logger import logger
from AutoTest.multi_device.plan import (
    FAIL,
    PASS,
    PLAN_FILENAME,
    ExecutedSegment,
    MultiDevicePlan,
    PlanValidationError,
    SegmentAttempt,
    create_initial_plan,
    load_plan,
    save_plan,
)
from AutoTest.multi_device.screenshots import find_final_screenshot, list_all_screenshots

# Planner 子进程超时：模型客户端自身 600s + 余量
PLANNER_SUBPROCESS_TIMEOUT = 660
# main.py 内部优雅超时相对外层 subprocess 超时的收尾余量（秒）
TASK_TIMEOUT_GRACE = 30
SEGMENTS_DIRNAME = "segments"


@dataclass
class MultiDeviceCaseResult:
    """单条多设备用例的执行结果。"""

    status: str  # PASS / FAIL
    reason: str
    plan_path: str


def run_planner_cli(base_dir: str, plan_path: str, config: str, timeout: float) -> tuple[bool, str]:
    """拉起总体 Planner 子进程，返回 (是否成功, 失败原因)。"""
    cmd = [sys.executable, "-m", "AutoTest.multi_device.planner", "--plan", plan_path]
    if config:
        cmd.extend(["--config", config])
    try:
        result = subprocess.run(cmd, timeout=timeout, cwd=base_dir, env=os.environ)
    except subprocess.TimeoutExpired:
        return False, f"总体 Planner 超时（>{timeout:.0f}s）"
    except Exception as e:  # noqa: BLE001 - 子进程异常统一归为规划失败
        return False, f"总体 Planner 进程异常: {e}"
    if result.returncode != 0:
        return False, f"总体 Planner 退出码 {result.returncode}（详见 planner-rounds/）"
    return True, ""


def _now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _conclusion_result(plan: MultiDevicePlan, plan_path: str) -> MultiDeviceCaseResult:
    conclusion = plan.conclusion
    assert conclusion is not None
    return MultiDeviceCaseResult(
        status=conclusion.status,
        reason=f"[Planner 终局] {conclusion.reason}",
        plan_path=plan_path,
    )


def _execute_one_segment(
    backend,
    plan: MultiDevicePlan,
    seg,
    seg_dir: str,
    remaining: float,
) -> ExecutedSegment:
    """执行单个段并返回已执行段记录（同时更新 plan 的 executed/pending 由调用方处理）。"""
    os.makedirs(seg_dir, exist_ok=True)
    start_time = _now_str()
    return_code = -1
    # main.py 内部优雅超时先于外层 subprocess 硬杀（留收尾时间产出规范 FAIL 报告）
    internal_timeout = max(int(remaining) - TASK_TIMEOUT_GRACE, 60)
    try:
        result = backend.execute_segment(
            seg.steps,
            seg_dir,
            plan.app_package,
            seg.device,
            timeout=max(int(remaining), 1),
            task_name=f"{plan.case_name} - {seg.id}",
            task_timeout=internal_timeout,
        )
        return_code = result.returncode
        status, reason = backend.check_result(seg_dir)
        if status == "UNKNOWN" and return_code != 0:
            status = "FAIL"
            reason = f"AutoTest进程异常退出（return_code={return_code}），请查看agent.log"
    except subprocess.TimeoutExpired:
        status, reason = "FAIL", f"段执行超时（超过剩余预算 {remaining:.0f}s）"
    except Exception as e:  # noqa: BLE001 - 段执行异常归为段失败
        status, reason = "FAIL", f"段执行异常: {e}"

    end_time = _now_str()
    all_shots = list_all_screenshots(seg_dir)
    attempt = SegmentAttempt(
        attempt_dir=seg_dir,
        result=status,
        reason=reason,
        final_screenshot=find_final_screenshot(seg_dir),
        screenshot_count=len(all_shots),
        start_time=start_time,
        end_time=end_time,
    )
    seg_status = "succeeded" if status == "PASS" else "failed"
    return ExecutedSegment(
        id=seg.id,
        device=seg.device,
        steps=seg.steps,
        status=seg_status,
        attempts=[attempt],
    )


def execute_multi_device_case(
    backend,
    case_name: str,
    test_steps: str,
    app_package: str,
    case_report_dir: str,
    devices: list[str],
    case_timeout: float,
) -> MultiDeviceCaseResult:
    """执行一条多设备用例的完整闭环。

    Args:
        backend: AutoTestBackend 实例（提供 base_dir/config/check_result/execute_segment）
        case_name: 用例名
        test_steps: 用例步骤原文
        app_package: 目标应用包名
        case_report_dir: 用例报告目录（plan.json、segments/、planner-rounds/ 落于此）
        devices: 设备序列号列表（去重、非空由调用方保证）
        case_timeout: 整条用例的秒级预算
    """
    plan_path = os.path.join(case_report_dir, PLAN_FILENAME)
    try:
        plan = create_initial_plan(case_name, test_steps, app_package, devices)
    except PlanValidationError as e:
        return MultiDeviceCaseResult(status=FAIL, reason=f"初始计划非法: {e}", plan_path=plan_path)
    save_plan(plan, plan_path)

    deadline = time.monotonic() + case_timeout

    def remaining_budget() -> float:
        return deadline - time.monotonic()

    # 初始规划
    budget = remaining_budget()
    if budget <= 0:
        return MultiDeviceCaseResult(FAIL, "用例预算耗尽（未开始规划）", plan_path)
    ok, err = run_planner_cli(backend.base_dir, plan_path, backend.config, min(PLANNER_SUBPROCESS_TIMEOUT, budget))
    if not ok:
        return MultiDeviceCaseResult(FAIL, f"初始规划失败: {err}", plan_path)

    try:
        plan = load_plan(plan_path)
    except (OSError, PlanValidationError) as e:
        return MultiDeviceCaseResult(FAIL, f"规划后 plan.json 不可读: {e}", plan_path)
    if plan.conclusion is not None:
        return _conclusion_result(plan, plan_path)

    while True:
        if plan.conclusion is not None:
            return _conclusion_result(plan, plan_path)
        if not plan.pending:
            return MultiDeviceCaseResult(
                FAIL, "计划无待执行段且无终局结论（Planner 输出异常）", plan_path
            )

        seg = plan.pending[0]
        budget = remaining_budget()
        if budget <= 0:
            return MultiDeviceCaseResult(FAIL, f"用例超时（>{case_timeout:.0f}s），未完成段 {seg.id}", plan_path)

        logger.info(
            f"[MultiDevice] 执行段 {seg.id}@{seg.device}（剩余预算 {budget:.0f}s）: {seg.steps[:80]}"
        )
        seg_dir = os.path.join(case_report_dir, SEGMENTS_DIRNAME, seg.id)
        record = _execute_one_segment(backend, plan, seg, seg_dir, budget)

        plan.executed.append(record)
        plan.pending = plan.pending[1:]
        save_plan(plan, plan_path)

        if record.status != "succeeded":
            latest = record.latest_attempt()
            reason = latest.reason if latest else ""
            return MultiDeviceCaseResult(
                FAIL,
                f"段 {record.id}@{record.device} 失败: {reason}",
                plan_path,
            )

        # 成功段：末态截图已记录，交总体 Planner 审阅并重写剩余计划
        budget = remaining_budget()
        if budget <= 0:
            return MultiDeviceCaseResult(
                FAIL, f"用例超时（>{case_timeout:.0f}s），段 {record.id} 后未及规划", plan_path
            )
        ok, err = run_planner_cli(
            backend.base_dir, plan_path, backend.config, min(PLANNER_SUBPROCESS_TIMEOUT, budget)
        )
        if not ok:
            return MultiDeviceCaseResult(FAIL, f"段 {record.id} 后规划失败: {err}", plan_path)

        try:
            plan = load_plan(plan_path)
        except (OSError, PlanValidationError) as e:
            return MultiDeviceCaseResult(FAIL, f"规划后 plan.json 不可读: {e}", plan_path)
