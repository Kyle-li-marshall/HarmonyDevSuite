"""多设备分段计划 plan.json 的数据模型、校验与原子读写。

plan.json 是多设备用例执行的唯一事实来源：

- ``executed``：已执行段记录（不可变，含每次尝试的结果、原因与末态截图路径）
- ``pending``：待执行段队列（总体 Planner 每轮可整体重写）
- ``conclusion``：终局判定（PASS/FAIL + 原因），非空表示用例已终结

文件写入使用同目录临时文件 + os.replace 原子替换，避免中断产生半写状态。
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

PASS = "PASS"
FAIL = "FAIL"

# Planner 单轮输出约束
MAX_PENDING_SEGMENTS = 20
MAX_STEPS_TEXT_LEN = 4000

PLAN_FILENAME = "plan.json"


class PlanValidationError(ValueError):
    """plan.json 内容或 Planner 决策不合法。"""


@dataclass
class SegmentAttempt:
    """一个段的一次执行尝试（重跑以新段 id 记录，此结构保留扩展位）。"""

    attempt_dir: str
    result: str  # PASS / FAIL / UNKNOWN
    reason: str = ""
    final_screenshot: str | None = None
    screenshot_count: int = 0
    start_time: str = ""
    end_time: str = ""

    def to_dict(self) -> dict:
        return {
            "attempt_dir": self.attempt_dir,
            "result": self.result,
            "reason": self.reason,
            "final_screenshot": self.final_screenshot,
            "screenshot_count": self.screenshot_count,
            "start_time": self.start_time,
            "end_time": self.end_time,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "SegmentAttempt":
        return cls(
            attempt_dir=str(data.get("attempt_dir", "")),
            result=str(data.get("result", "")),
            reason=str(data.get("reason", "")),
            final_screenshot=data.get("final_screenshot"),
            screenshot_count=int(data.get("screenshot_count", 0)),
            start_time=str(data.get("start_time", "")),
            end_time=str(data.get("end_time", "")),
        )


@dataclass
class ExecutedSegment:
    """已执行段：执行完成后追加到 executed，此后不可变。"""

    id: str
    device: str
    steps: str
    status: str  # succeeded / failed
    attempts: list[SegmentAttempt] = field(default_factory=list)

    def latest_attempt(self) -> SegmentAttempt | None:
        return self.attempts[-1] if self.attempts else None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "device": self.device,
            "steps": self.steps,
            "status": self.status,
            "attempts": [a.to_dict() for a in self.attempts],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ExecutedSegment":
        return cls(
            id=str(data.get("id", "")),
            device=str(data.get("device", "")),
            steps=str(data.get("steps", "")),
            status=str(data.get("status", "")),
            attempts=[SegmentAttempt.from_dict(a) for a in data.get("attempts", [])],
        )


@dataclass
class PlannedSegment:
    """待执行段：由总体 Planner 产出，编排循环按顺序消费。"""

    id: str
    device: str
    steps: str

    def to_dict(self) -> dict:
        return {"id": self.id, "device": self.device, "steps": self.steps}

    @classmethod
    def from_dict(cls, data: dict) -> "PlannedSegment":
        return cls(
            id=str(data.get("id", "")),
            device=str(data.get("device", "")),
            steps=str(data.get("steps", "")),
        )


@dataclass
class Conclusion:
    """终局判定。status 只能是 PASS 或 FAIL。"""

    status: str
    reason: str

    def to_dict(self) -> dict:
        return {"status": self.status, "reason": self.reason}

    @classmethod
    def from_dict(cls, data: dict) -> "Conclusion":
        return cls(status=str(data.get("status", "")), reason=str(data.get("reason", "")))


@dataclass
class MultiDevicePlan:
    """多设备用例执行计划（plan.json 的内存形态）。

    device_accounts: 设备序列号 → 登录账号真实标识（应用内可搜索到的姓名/昵称），
    由总体 Planner 从用例原文提取建立；段步骤中引用账号必须使用真实名。
    """

    case_name: str
    test_steps: str
    app_package: str
    devices: list[str]
    version: int = 1
    device_accounts: dict[str, str] = field(default_factory=dict)
    executed: list[ExecutedSegment] = field(default_factory=list)
    pending: list[PlannedSegment] = field(default_factory=list)
    conclusion: Conclusion | None = None

    def to_dict(self) -> dict:
        return {
            "case_name": self.case_name,
            "test_steps": self.test_steps,
            "app_package": self.app_package,
            "devices": list(self.devices),
            "version": self.version,
            "device_accounts": dict(self.device_accounts),
            "executed": [s.to_dict() for s in self.executed],
            "pending": [s.to_dict() for s in self.pending],
            "conclusion": self.conclusion.to_dict() if self.conclusion else None,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "MultiDevicePlan":
        conclusion = data.get("conclusion")
        plan = cls(
            case_name=str(data.get("case_name", "")),
            test_steps=str(data.get("test_steps", "")),
            app_package=str(data.get("app_package", "")),
            devices=[str(d) for d in data.get("devices", [])],
            version=int(data.get("version", 1)),
            device_accounts={
                str(sn): str(name)
                for sn, name in (data.get("device_accounts") or {}).items()
                if str(name).strip()
            },
            executed=[ExecutedSegment.from_dict(s) for s in data.get("executed", [])],
            pending=[PlannedSegment.from_dict(s) for s in data.get("pending", [])],
            conclusion=Conclusion.from_dict(conclusion) if conclusion else None,
        )
        _validate_plan(plan)
        return plan


def _validate_plan(plan: MultiDevicePlan) -> None:
    if not plan.devices:
        raise PlanValidationError("plan.json 缺少 devices（至少一台设备）")
    if len(set(plan.devices)) != len(plan.devices):
        raise PlanValidationError("plan.json devices 存在重复序列号")
    if not plan.test_steps:
        raise PlanValidationError("plan.json 缺少 test_steps（用例步骤原文）")
    if plan.conclusion is not None and plan.conclusion.status not in (PASS, FAIL):
        raise PlanValidationError(f"conclusion.status 非法: {plan.conclusion.status}")
    for sn in plan.device_accounts:
        if sn not in plan.devices:
            raise PlanValidationError(f"device_accounts 引用未知设备: {sn}")
    seen_ids: set[str] = set()
    for seg in plan.executed:
        if seg.id in seen_ids:
            raise PlanValidationError(f"executed 段 id 重复: {seg.id}")
        seen_ids.add(seg.id)
        if seg.device not in plan.devices:
            raise PlanValidationError(f"executed 段 {seg.id} 引用未知设备: {seg.device}")
        if seg.status not in ("succeeded", "failed"):
            raise PlanValidationError(f"executed 段 {seg.id} status 非法: {seg.status}")
    for seg in plan.pending:
        if seg.id in seen_ids:
            raise PlanValidationError(f"pending 段 id 重复: {seg.id}")
        seen_ids.add(seg.id)
        if seg.device not in plan.devices:
            raise PlanValidationError(f"pending 段 {seg.id} 引用未知设备: {seg.device}")
        if not seg.steps.strip():
            raise PlanValidationError(f"pending 段 {seg.id} steps 为空")


def create_initial_plan(
    case_name: str,
    test_steps: str,
    app_package: str,
    devices: list[str],
    device_accounts: dict[str, str] | None = None,
) -> MultiDevicePlan:
    """创建初始计划：无分段、无结论，等待总体 Planner 首轮拆分。

    device_accounts 通常由总体 Planner 从用例原文提取；也可由调用方预置。
    """
    if not devices:
        raise PlanValidationError("多设备执行至少需要一台设备")
    if len(set(devices)) != len(devices):
        raise PlanValidationError("设备序列号列表存在重复")
    accounts = {str(sn): str(name).strip() for sn, name in (device_accounts or {}).items() if str(name).strip()}
    for sn in accounts:
        if sn not in devices:
            raise PlanValidationError(f"device_accounts 引用未知设备: {sn}")
    return MultiDevicePlan(
        case_name=case_name,
        test_steps=test_steps,
        app_package=app_package,
        devices=list(devices),
        device_accounts=accounts,
    )


def save_plan(plan: MultiDevicePlan, path: str) -> None:
    """原子写入 plan.json：同目录临时文件 + os.replace。"""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(plan.to_dict(), f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_path, path)


def load_plan(path: str) -> MultiDevicePlan:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return MultiDevicePlan.from_dict(data)


def _max_segment_number(plan: MultiDevicePlan) -> int:
    """扫描 executed + pending，返回最大段号（seg-XXX 的 XXX）。"""
    max_num = 0
    for seg in list(plan.executed) + list(plan.pending):
        if seg.id.startswith("seg-"):
            try:
                max_num = max(max_num, int(seg.id[4:]))
            except ValueError:
                continue
    return max_num


def next_segment_id(plan: MultiDevicePlan) -> str:
    """生成下一个段 id：seg-001 起单调递增，全局唯一。"""
    return f"seg-{_max_segment_number(plan) + 1:03d}"


def parse_planner_decision(raw_text: str) -> dict:
    """解析总体 Planner 的原始输出文本为决策 dict。

    容忍 markdown 代码围栏，只提取第一个 JSON 对象。不做业务校验
    （由 merge_planner_decision 完成）。
    """
    text = raw_text.strip()
    if text.startswith("```"):
        # 去掉 ```json / ``` 围栏
        first_newline = text.find("\n")
        if first_newline != -1:
            text = text[first_newline + 1 :]
        if text.rstrip().endswith("```"):
            text = text.rstrip()[:-3]
        text = text.strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise PlanValidationError("Planner 输出中未找到 JSON 对象")
    try:
        decision = json.loads(text[start : end + 1])
    except json.JSONDecodeError as e:
        raise PlanValidationError(f"Planner 输出 JSON 解析失败: {e}") from e
    if not isinstance(decision, dict):
        raise PlanValidationError("Planner 输出必须是 JSON 对象")
    return decision


def _merge_device_accounts(plan: MultiDevicePlan, decision: dict) -> None:
    """合并决策中的 device_accounts（可选字段）：设备序列号 → 登录账号真实标识。

    出现即整体替换；键必须是已知设备，空值条目被过滤；无该字段时保持不变。
    """
    accounts = decision.get("device_accounts")
    if accounts is None:
        return
    if not isinstance(accounts, dict):
        raise PlanValidationError("device_accounts 必须是 {设备序列号: 账号名} 对象")
    cleaned: dict[str, str] = {}
    for sn, name in accounts.items():
        sn = str(sn)
        if sn not in plan.devices:
            raise PlanValidationError(f"device_accounts 引用未知设备: {sn!r}")
        if isinstance(name, str) and name.strip():
            cleaned[sn] = name.strip()
    plan.device_accounts = cleaned


def merge_planner_decision(plan: MultiDevicePlan, decision: dict) -> MultiDevicePlan:
    """将 Planner 决策合并进计划（原地修改并返回），并做全部业务校验。

    决策契约::

        {
          "action": "continue" | "conclude",
          "device_accounts": {"sn": "账号真实名"},                  # 可选，建立/更新映射
          "conclusion": {"status": "PASS"|"FAIL", "reason": "..."},   # conclude 必填
          "pending": [{"device": "sn", "steps": "..."}]              # continue 必填
        }
    """
    action = decision.get("action")
    if action not in ("continue", "conclude"):
        raise PlanValidationError(f"decision.action 非法: {action!r}（只能是 continue/conclude）")

    # device_accounts 与 action 正交：continue/conclude 均可携带（如 conclude 时补记映射）
    _merge_device_accounts(plan, decision)

    if action == "conclude":
        conclusion = decision.get("conclusion")
        if not isinstance(conclusion, dict):
            raise PlanValidationError("conclude 决策缺少 conclusion 对象")
        status = conclusion.get("status")
        if status not in (PASS, FAIL):
            raise PlanValidationError(f"conclusion.status 非法: {status!r}")
        reason = str(conclusion.get("reason", "")).strip()
        if not reason:
            raise PlanValidationError("conclusion.reason 不能为空")
        plan.conclusion = Conclusion(status=status, reason=reason)
        plan.pending = []
        plan.version += 1
        return plan

    # action == continue：整体重写剩余计划
    pending_raw = decision.get("pending")
    if not isinstance(pending_raw, list) or not pending_raw:
        raise PlanValidationError("continue 决策的 pending 不能为空（没有剩余工作时应 conclude）")
    if len(pending_raw) > MAX_PENDING_SEGMENTS:
        raise PlanValidationError(f"pending 段数超上限: {len(pending_raw)} > {MAX_PENDING_SEGMENTS}")

    # 第一遍：全量校验，不修改计划（失败时保持原状）
    validated: list[tuple[str, str]] = []
    for idx, item in enumerate(pending_raw):
        if not isinstance(item, dict):
            raise PlanValidationError(f"pending[{idx}] 不是对象")
        device = item.get("device")
        steps = item.get("steps")
        if not isinstance(device, str) or device not in plan.devices:
            raise PlanValidationError(f"pending[{idx}] 引用未知设备: {device!r}")
        if not isinstance(steps, str) or not steps.strip():
            raise PlanValidationError(f"pending[{idx}] steps 为空")
        if len(steps) > MAX_STEPS_TEXT_LEN:
            raise PlanValidationError(f"pending[{idx}] steps 超长: {len(steps)} > {MAX_STEPS_TEXT_LEN}")
        validated.append((device, steps))

    # 第二遍：整体替换 pending。内容（device+steps）未变的段保留原 id
    # （跨轮次稳定引用），新增或变更的段基于现有最大段号分配新 id。
    old_pending = {(s.device, s.steps): s.id for s in plan.pending}
    counter = _max_segment_number(plan) + 1
    used_ids: set[str] = set()
    new_pending: list[PlannedSegment] = []
    for device, steps in validated:
        old_id = old_pending.get((device, steps))
        if old_id and old_id not in used_ids:
            seg_id = old_id
        else:
            seg_id = f"seg-{counter:03d}"
            counter += 1
        used_ids.add(seg_id)
        new_pending.append(PlannedSegment(id=seg_id, device=device, steps=steps))
    plan.pending = new_pending
    plan.conclusion = None
    plan.version += 1
    return plan


def planner_view(plan: MultiDevicePlan) -> dict:
    """构造发给总体 Planner 的计划视图（只含必要事实，截图路径由 CLI 侧解析）。"""
    executed_view = []
    for seg in plan.executed:
        latest = seg.latest_attempt()
        executed_view.append(
            {
                "id": seg.id,
                "device": seg.device,
                "steps": seg.steps,
                "status": seg.status,
                "result": latest.result if latest else "",
                "reason": latest.reason if latest else "",
                "final_screenshot": latest.final_screenshot if latest else None,
            }
        )
    return {
        "case_name": plan.case_name,
        "test_steps": plan.test_steps,
        "app_package": plan.app_package,
        "devices": plan.devices,
        "device_accounts": dict(plan.device_accounts),
        "executed": executed_view,
        "pending": [s.to_dict() for s in plan.pending],
    }
