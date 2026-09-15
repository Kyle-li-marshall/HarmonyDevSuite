"""多设备总体 Planner CLI。

每轮以独立子进程运行（无状态），由编排循环（orchestrator.py）拉起：

    python -m AutoTest.multi_device.planner --plan <plan.json> [--config <yaml>]

职责：
1. 读取 plan.json（含已执行段记录与末态截图路径）；
2. 组装多模态请求（用例改写 Skill + 计划视图 + 末态截图）；
3. 调用 decision 模型（按 decision_models 顺序 fallback）；
4. 校验决策 JSON，合并进计划并原子写回 plan.json；
5. 每轮输出审计文件 planner-rounds/round-<version>.json。

退出码：0 成功；1 失败（含模型不可用、输出连续非法）。
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from AutoTest.common.config import config_manager
from AutoTest.common.logger import logger
from AutoTest.execution.skill.skill_manager import SkillManager
from AutoTest.multi_device.plan import (
    MultiDevicePlan,
    PlanValidationError,
    load_plan,
    merge_planner_decision,
    parse_planner_decision,
    planner_view,
    save_plan,
)

SKILLS_DIR = Path(__file__).resolve().parent / "skills"
DEFAULT_SKILL_NAME = "case-split"
ROUNDS_DIRNAME = "planner-rounds"

# 规划输出偏确定性的生成参数
PLANNER_TEMPERATURE = 0.1
PLANNER_MAX_TOKENS = 8192
PLANNING_MIME = "image/jpeg"


def load_skill_content(skill_name: str) -> str:
    """加载多设备技能目录下的 SKILL.md 正文。"""
    manager = SkillManager()
    manager.load_skills(str(SKILLS_DIR))
    content = manager.get_skill_content(skill_name)
    if not content:
        available = ", ".join(manager.list_skills()) or "无"
        raise PlanValidationError(
            f"未找到总体 Planner 技能 {skill_name!r}（{SKILLS_DIR}，可用: {available}）"
        )
    return content


def build_system_prompt(skill_content: str, plan: MultiDevicePlan) -> str:
    accounts_note = (
        "已建立的设备账号映射: " + ", ".join(f"{sn} → {name}" for sn, name in plan.device_accounts.items())
        if plan.device_accounts
        else "尚未建立设备账号映射（用例未提供账号信息时，先输出读账号探针段，"
        "从各设备末态截图识别登录账号名建立 device_accounts，再输出业务段）"
    )
    return (
        "你是多设备测试用例执行的总体 Planner，负责把一条用例拆分为按设备分段的"
        "线性执行计划，并在每段执行后依据末态截图调整剩余计划或给出终局判定。\n\n"
        f"# 方法论（必须遵循）\n\n{skill_content}\n\n"
        f"# 当前任务上下文\n\n"
        f"- 用例名: {plan.case_name}\n"
        f"- 设备列表（设备即角色，按序绑定账号，已预登录）: {', '.join(plan.devices)}\n"
        f"- {accounts_note}\n"
        "- 段与段之间严格串行执行；每段由单设备执行 Agent 完成。\n"
        "- 已执行段不可撤销；你只能重写剩余 pending 队列或给出终局结论。\n"
    )


def collect_screenshot_entries(plan: MultiDevicePlan, max_images: int) -> list[tuple[str, str]]:
    """按时间顺序收集已执行段可用的末态截图（最多 max_images 张，取最近的）。

    返回 (seg_id, path) 列表；只收录文件仍存在的截图，
    保证文本标签与实际附件严格一致。
    """
    entries: list[tuple[str, str]] = []
    for seg in plan.executed:
        latest = seg.latest_attempt()
        if latest and latest.final_screenshot and os.path.isfile(latest.final_screenshot):
            entries.append((seg.id, latest.final_screenshot))
    return entries[-max_images:] if max_images > 0 else []


def _device_of(plan: MultiDevicePlan, seg_id: str) -> str:
    """按段 id 查设备（用于截图标签）。"""
    for seg in plan.executed:
        if seg.id == seg_id:
            return seg.device
    return "?"


def build_user_content(plan: MultiDevicePlan, max_images: int) -> list[dict[str, Any]]:
    """构造多模态 user content：计划视图 JSON + 已执行段末态截图。"""
    view = planner_view(plan)
    entries = collect_screenshot_entries(plan, max_images)
    if entries:
        shot_note = (
            "\n\n随附截图（按时间顺序，与已执行段对应）: "
            + ", ".join(f"{seg_id}@{_device_of(plan, seg_id)}" for seg_id, _ in entries)
        )
    else:
        shot_note = ""
    text = (
        "当前计划状态（JSON）:\n"
        f"{json.dumps(view, ensure_ascii=False, indent=2)}\n"
        f"{shot_note}\n\n"
        "请依据以上状态输出下一轮决策（严格 JSON，遵守输出契约）。"
    )
    parts: list[dict[str, Any]] = [{"type": "text", "text": text}]
    for _seg_id, path in entries:
        with open(path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("ascii")
        parts.append({"type": "image_url", "image_url": {"url": f"data:{PLANNING_MIME};base64,{b64}"}})
    return parts


async def call_decision_model(config, messages: list[dict[str, Any]]) -> str:
    """按 decision_models 顺序调用模型，返回首个成功的文本输出。

    单个模型内部由 openai 客户端重试（max_retries=3），这里只做跨模型 fallback。
    """
    from AutoTest.common.model_factory import create_client_from_dict

    last_error: Exception | None = None
    for model_conf in config.decision_models:
        name = model_conf.get("name", "")
        if not name:
            continue
        try:
            client, _settings = create_client_from_dict(model_conf)
            logger.info(f"[MultiDevicePlanner] 调用决策模型: {name}")
            response = await client.chat.completions.create(
                model=name,
                messages=messages,
                temperature=PLANNER_TEMPERATURE,
                max_tokens=PLANNER_MAX_TOKENS,
            )
            content = response.choices[0].message.content
            if not content:
                raise PlanValidationError("模型返回空内容")
            return content
        except Exception as e:  # noqa: BLE001 - 跨模型 fallback 需捕获全部异常
            logger.warning(f"[MultiDevicePlanner] 模型 {name} 调用失败: {e}，切换下一个")
            last_error = e
    raise RuntimeError(f"全部 decision 模型调用失败: {last_error}")


def write_round_file(plan_path: str, round_index: int, payload: dict) -> None:
    """写入本轮审计文件（无论成败），用于事后归因。"""
    rounds_dir = os.path.join(os.path.dirname(os.path.abspath(plan_path)), ROUNDS_DIRNAME)
    os.makedirs(rounds_dir, exist_ok=True)
    round_file = os.path.join(rounds_dir, f"round-{round_index:03d}.json")
    payload = {"timestamp": datetime.now().isoformat(), **payload}
    tmp = round_file + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    os.replace(tmp, round_file)


async def run_planner(plan_path: str, config, max_images: int, max_retries: int) -> int:
    try:
        plan = load_plan(plan_path)
    except (OSError, PlanValidationError, json.JSONDecodeError) as e:
        logger.error(f"[MultiDevicePlanner] plan.json 加载失败: {e}")
        return 1

    try:
        skill_content = load_skill_content(DEFAULT_SKILL_NAME)
    except PlanValidationError as e:
        logger.error(f"[MultiDevicePlanner] {e}")
        return 1

    if plan.conclusion is not None:
        logger.info("[MultiDevicePlanner] 计划已有终局结论，无需再规划")
        return 0

    system_prompt = build_system_prompt(skill_content, plan)
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": build_user_content(plan, max_images)},
    ]

    version_before = plan.version
    last_error = ""
    for attempt in range(1, max_retries + 1):
        logger.info(f"[MultiDevicePlanner] 第 {attempt}/{max_retries} 次请求")
        try:
            raw_output = await call_decision_model(config, messages)
        except (RuntimeError, PlanValidationError) as e:
            last_error = f"模型调用失败: {e}"
            write_round_file(
                plan_path,
                version_before + attempt,
                {"plan_version_before": version_before, "attempt": attempt, "error": last_error},
            )
            continue

        try:
            decision = parse_planner_decision(raw_output)
            merge_planner_decision(plan, decision)
        except PlanValidationError as e:
            last_error = str(e)
            logger.warning(f"[MultiDevicePlanner] 输出不合法（第 {attempt} 次）: {last_error}")
            write_round_file(
                plan_path,
                version_before + attempt,
                {
                    "plan_version_before": version_before,
                    "attempt": attempt,
                    "raw_output": raw_output,
                    "error": last_error,
                },
            )
            # 将错误反馈给模型，要求按契约重试
            messages.append({"role": "assistant", "content": raw_output})
            messages.append(
                {
                    "role": "user",
                    "content": (
                        f"你上一轮输出不合法：{last_error}。\n"
                        "请严格按输出契约重新输出 JSON，不要输出任何其他内容。"
                    ),
                }
            )
            continue

        save_plan(plan, plan_path)
        write_round_file(
            plan_path,
            plan.version,
            {
                "plan_version_before": version_before,
                "attempt": attempt,
                "raw_output": raw_output,
                "decision": decision,
                "merged": {
                    "pending": [s.to_dict() for s in plan.pending],
                    "conclusion": plan.conclusion.to_dict() if plan.conclusion else None,
                },
            },
        )
        action = "conclude" if plan.conclusion else f"continue({len(plan.pending)} 段)"
        logger.info(f"[MultiDevicePlanner] 决策已合并: {action}，计划版本 v{plan.version}")
        return 0

    logger.error(f"[MultiDevicePlanner] 连续 {max_retries} 次未获得合法决策: {last_error}")
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="多设备总体 Planner：拆分用例并维护分段计划")
    parser.add_argument("--plan", required=True, help="plan.json 路径（读入并写回）")
    parser.add_argument("--config", default=None, help="平台覆盖配置文件路径（默认 config/config.yaml）")
    parser.add_argument("--max-images", type=int, default=8, help="回传给模型的末态截图上限（默认 8）")
    parser.add_argument("--max-retries", type=int, default=3, help="输出非法时的重试次数（默认 3）")
    args = parser.parse_args()

    config_manager.load_file_config(args.config)
    config = config_manager.get_effective_config()
    if not config.decision_models:
        logger.error("决策模型未配置（config.yaml decision_model），无法运行总体 Planner")
        return 1

    return asyncio.run(run_planner(args.plan, config, args.max_images, args.max_retries))


if __name__ == "__main__":
    sys.exit(main())
