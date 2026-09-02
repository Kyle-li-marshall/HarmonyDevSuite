"""执行结果解析：V2 输出解析与失败检测。"""

import json
import re
from typing import Any

FAILURE_KEYWORDS = [
    "无法",
    "未找到",
    "不存在",
    "失败",
    "错误",
    "不能执行",
    "无法完成",
    "没有找到",
    "不能",
    "无能为力",
    "不可能",
]

SUCCESS_PATTERN = re.compile(r"\[SUCCESS\]\s*(.+)", re.DOTALL)
FAILURE_PATTERN = re.compile(r"\[FAILURE\]\s*(.+)", re.DOTALL)
FAILED_STEP_PATTERN = re.compile(r"\[FAILED_STEP\]\s*(.+)", re.DOTALL)
STEP_PATTERN = re.compile(r"\[STEP\]\s*(.+)", re.DOTALL)


def parse_v2_output(output: str) -> dict[str, Any]:
    """解析 V2 prompt 的结构化输出格式。"""
    result = {
        "success": True,
        "result": output,
        "history": [],
        "failure_reason": None,
        "replan_required": False,
        "failed_step": None,
    }

    failure_match = FAILURE_PATTERN.search(output)
    if failure_match:
        result["success"] = False
        result["result"] = failure_match.group(1).strip()
        result["failure_reason"] = failure_match.group(1).strip()
        result["replan_required"] = True

        failed_step_match = FAILED_STEP_PATTERN.search(output)
        if failed_step_match:
            result["failed_step"] = failed_step_match.group(1).strip()
    else:
        success_match = SUCCESS_PATTERN.search(output)
        if success_match:
            result["result"] = success_match.group(1).strip()

    for step_match in STEP_PATTERN.finditer(output):
        result["history"].append(step_match.group(1).strip())

    if not result["history"]:
        lines = output.split("\n")
        for line in lines:
            if "[SUCCESS]" in line or "[FAILURE]" in line or "[FAILED_STEP]" in line or "[STEP]" in line:
                continue
            if line.strip() and len(line.strip()) > 10:
                result["history"].append(line.strip())
                break

    return result


def detect_failure(result: str) -> tuple[bool, str, str | None]:
    """检测执行结果是否失败，返回 (is_failed, failure_reason, failed_step)。"""
    try:
        if result.startswith("{") or result.startswith("["):
            data = json.loads(result)
            if isinstance(data, dict):
                if "success" in data:
                    return not data["success"], data.get("failure_reason", ""), data.get("failed_step")
                result_text = data.get("result", "")
                if result_text:
                    for keyword in FAILURE_KEYWORDS:
                        if keyword in result_text:
                            return True, result_text, data.get("failed_step")
    except json.JSONDecodeError:
        pass

    parsed = parse_v2_output(result)
    if parsed["success"] is False:
        return True, parsed["failure_reason"], parsed["failed_step"]

    for keyword in FAILURE_KEYWORDS:
        if keyword in result:
            return True, result, None

    return False, "", None
