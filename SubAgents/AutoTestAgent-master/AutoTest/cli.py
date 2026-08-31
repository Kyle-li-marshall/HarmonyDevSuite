"""CLI 批量执行辅助：用例文件解析与批量运行总览。

从 main.py 提取的批量用例循环逻辑，main.py 仅保留参数解析与装配。
run_batch 接收 decision_cli/playback_cli 作为回调，避免循环依赖。
"""

import asyncio
import copy
import json
import os
import re

from hypium import UiDriver

from AutoTest.common.logger import logger
from AutoTest.common.model_call_stats import format_model_call_summary, get_model_call_stats, reset_model_call_stats
from AutoTest.driver.hdc.apps import get_package_name
from AutoTest.report.summary import generate_summary_report


def parse_task_file(file_path: str) -> list[dict]:
    """解析 MD 格式的测试用例文件。"""
    if not os.path.isfile(file_path):
        logger.error(f"用例文件不存在: {file_path}")
        return []

    with open(file_path, encoding="utf-8") as f:
        content = f.read()

    case_blocks = content.split("---")
    test_cases = []

    for block in case_blocks:
        block = block.strip()
        if not block:
            continue

        if block.startswith("## 用例描述："):
            lines = block.split("\n", 1)
            if len(lines) < 2:
                continue

            case_name = lines[0].replace("## 用例描述：", "").strip()
            task_content = lines[1].strip()

            if case_name and task_content:
                test_cases.append({"name": case_name, "task": task_content})

    logger.info(f"解析到 {len(test_cases)} 个测试用例")
    return test_cases


def read_case_total_tokens(report_dir: str) -> int:
    """从用例报告目录的 JSON 报告中读取该用例的 token 总消耗。"""
    if not report_dir or not os.path.isdir(report_dir):
        return 0
    for filename in os.listdir(report_dir):
        if filename.endswith(".json"):
            try:
                with open(os.path.join(report_dir, filename), encoding="utf-8") as f:
                    return json.load(f).get("total_tokens", {}).get("total", 0)
            except (OSError, ValueError):
                return 0
    return 0


def parse_case_result(task_result: str) -> str:
    """根据 task_result 解析用例执行结果: PASS / FAIL / UNKNOWN。"""
    if not task_result:
        return "UNKNOWN"
    if task_result.startswith("Error:"):
        return "FAIL"
    match = re.search(r"结果\s*[:：]\s*(不?通过)", task_result)
    if match:
        return "PASS" if match.group(1) == "通过" else "FAIL"
    return "UNKNOWN"


async def run_batch(args, config, run_decision, run_playback) -> None:
    """批量执行测试用例文件，汇总结果。"""
    test_cases = parse_task_file(args.task_file)
    if not test_cases:
        logger.error("未解析到有效测试用例，请检查用例文件格式")
        return

    all_results = []
    grand_total_tokens = 0
    grand_model_stats: dict[str, dict[str, float]] = {}
    total_start_time = asyncio.get_event_loop().time()

    for idx, case in enumerate(test_cases, 1):
        logger.info(f"\n{'=' * 60}")
        logger.info(f"执行用例 {idx}/{len(test_cases)}: {case['name']}")
        logger.info(f"{'=' * 60}")

        temp_driver = None
        try:
            temp_driver = UiDriver.connect(report_path=args.report_dir)
            app_name = args.app_name.strip()
            bundle_name = get_package_name(app_name)
            if not bundle_name:
                logger.warning(
                    f"未在应用映射中找到 '--app-name={app_name}'，"
                    f"将尝试将其作为 bundle name 直接停止；如需映射请更新 APP_PACKAGES"
                )
                bundle_name = app_name
            logger.info(f"[Cleanup] 停止应用 bundle: {bundle_name} (来自 --app-name={app_name})")
            temp_driver.stop_app(bundle_name)
            temp_driver.wait(2)
        except Exception as e:
            logger.warning(f"用例前置清理停止应用失败，跳过: {e}")
        finally:
            if temp_driver is not None:
                try:
                    temp_driver.close()
                except Exception as e:
                    logger.warning(f"关闭 temp_driver 失败: {e}")

        case_report_dir = args.report_dir
        safe_case_name = ""
        if case_report_dir:
            safe_case_name = "".join([c for c in case["name"] if c.isalnum() or c in (" ", "-", "_")]).rstrip()
            case_report_dir = os.path.join(case_report_dir, safe_case_name)
            os.makedirs(case_report_dir, exist_ok=True)

        case_args = copy.deepcopy(args)
        case_args.task = case["task"]
        case_args.task_name = case["name"]
        case_args.report_dir = case_report_dir

        case_start_time = asyncio.get_event_loop().time()
        reset_model_call_stats()
        try:
            task_result = None
            if args.playback:
                task_result = await run_playback(case_args, config)
                case_status = "success"
            else:
                if not config.decision_base_url or not config.decision_model_name:
                    logger.error("Error: Decision model not configured. Please check config.yaml or env vars.")
                    all_results.append(
                        {
                            "name": case["name"],
                            "status": "fail",
                            "error": "Decision model not configured",
                            "case_result": "FAIL",
                            "duration": 0,
                            "report_dir": case_report_dir,
                            "report_path": "",
                        }
                    )
                    continue
                task_result = await run_decision(case_args, config)
                case_status = "success"

            case_duration = asyncio.get_event_loop().time() - case_start_time

            report_path = ""
            if case_report_dir and os.path.exists(case_report_dir):
                for filename in os.listdir(case_report_dir):
                    if filename.endswith(".html") and filename != "index.html":
                        report_path = f"./{safe_case_name}/{filename}"
                        break

            case_result = parse_case_result(task_result)
            case_tokens = read_case_total_tokens(case_report_dir)
            grand_total_tokens += case_tokens

            all_results.append(
                {
                    "name": case["name"],
                    "status": case_status,
                    "case_result": case_result,
                    "duration": case_duration,
                    "report_dir": case_report_dir,
                    "report_path": report_path,
                    "total_tokens": case_tokens,
                }
            )

            logger.info(f"用例 {case['name']} 模型调用耗时")
            logger.info(format_model_call_summary())
            case_model_stats = get_model_call_stats()
            for layer, entry in case_model_stats.items():
                acc = grand_model_stats.setdefault(layer, {"total": 0.0, "count": 0})
                acc["total"] += entry["total"]
                acc["count"] += entry["count"]
        except Exception as e:
            case_duration = asyncio.get_event_loop().time() - case_start_time
            logger.exception(f"用例 {case['name']} 执行失败: {e}")
            all_results.append(
                {
                    "name": case["name"],
                    "status": "fail",
                    "case_result": "FAIL",
                    "error": str(e),
                    "duration": case_duration,
                    "report_dir": case_report_dir,
                    "report_path": "",
                    "total_tokens": 0,
                }
            )

    total_duration = asyncio.get_event_loop().time() - total_start_time
    success_count = sum(1 for r in all_results if r.get("case_result") == "PASS")
    fail_count = sum(1 for r in all_results if r.get("case_result") == "FAIL")

    logger.info(f"\n{'=' * 60}")
    logger.info("批量执行总览")
    logger.info(f"{'=' * 60}")
    logger.info(f"总用例数: {len(all_results)}")
    logger.info(f"成功: {success_count}")
    logger.info(f"失败: {fail_count}")
    logger.info(f"总耗时: {total_duration:.2f}s")
    logger.info(f"通过率: {(success_count / len(all_results) * 100):.1f}%")
    logger.info(f"总Token消耗: {grand_total_tokens}")
    logger.info("模型调用耗时总计")
    logger.info(format_model_call_summary(grand_model_stats))
    logger.info(f"{'=' * 60}")

    if fail_count > 0:
        logger.info("\n失败用例:")
        for r in all_results:
            if r.get("case_result") == "FAIL":
                logger.info(f"  - {r['name']}: {r.get('error', r.get('case_result', '失败'))}")

    if args.report_dir:
        generate_summary_report(all_results, total_duration, args.report_dir, total_tokens=grand_total_tokens)
