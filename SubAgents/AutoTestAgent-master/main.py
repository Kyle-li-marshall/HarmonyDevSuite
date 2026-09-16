import argparse
import asyncio
import datetime
import hashlib
import os
import sys
import uuid

from AutoTest.cli import run_batch
from AutoTest.common.config import config_manager
from AutoTest.common.log_context import case_log_scope
from AutoTest.common.logger import configure_logger, logger
from AutoTest.common.model_call_stats import format_model_call_summary
from AutoTest.common.runtime import runtime as agent_registry
from AutoTest.driver.hdc_device import HDCDevice
from AutoTest.execution.memory.tool_player import ToolPlayer
from AutoTest.execution.memory.tool_recorder import ToolRecorder
from AutoTest.execution.planner.decision import create_session_input_filter, decision
from AutoTest.execution.planner.decision_hooks import DecisionHooks
from AutoTest.execution.planner.planner_agent import create_planner_agent
from AutoTest.execution.skill.skill_manager import SkillManager
from AutoTest.execution.tools.mcp_tools import load_tools_from_directory
from AutoTest.execution.verify.agent import VerifyAgent
from AutoTest.report import ReportGenerator


async def decision_cli(args, config):
    load_tools_from_directory(
        os.path.join(os.path.dirname(__file__), "AutoTest", "execution", "tools", "mcp_tools", "custom")
    )

    SkillManager().load_skills(os.path.join(os.path.dirname(__file__), "AutoTest", "execution", "skill", "skills"))

    # Initialize Report Generator
    report_generator = ReportGenerator(args.task, args.task_name, output_dir=args.report_dir)

    # Create hdc Device directly
    try:
        hdc_device = HDCDevice(args.device, args.ip, args.port, report_generator=report_generator, config=config)
    except Exception as e:
        logger.exception(f"HDC device initialization failed: {e}")
        task_result = f"Error: 任务结果: 不通过，设备初始化失败: {e}"
        report_generator.task_start()
        report_generator.task_end(task_result=task_result)
        return task_result

    # init 验证工具
    verify_agent = VerifyAgent(report_generator, config, hdc_device)
    agent_registry.set_verify_agent(verify_agent)

    # 平台通过 AutoTest.batch 传入 --app-package（被测应用包名，用于执行前预启动应用）。
    # 新架构 decision_cli 暂不预启动应用；记录包名供后续节点按需使用。
    if getattr(args, "app_package", None):
        logger.info(f"[bridge] app_package={args.app_package}（新架构 decision_cli 暂不预启动，由用例步骤处理）")

    # 绑定用例运行标识（UUID 短码）到日志上下文（含派生工作线程），迟到日志可明确归属
    case_id = uuid.uuid4().hex[:8]
    with case_log_scope(case_id):
        logger.info(f"用例标识 {case_id}: {args.task_name or '单任务'}")
        # 录制目录与回放共用 --memory-dir，保证录制/回放落盘对称
        memory_dir = getattr(args, "memory_dir", "") or "memory"
        return await decision(args.task, config, report_generator, hdc_device, memory_dir=memory_dir)


async def playback_cli(args, config):
    load_tools_from_directory(
        os.path.join(os.path.dirname(__file__), "AutoTest", "execution", "tools", "mcp_tools", "custom")
    )

    SkillManager().load_skills(os.path.join(os.path.dirname(__file__), "AutoTest", "execution", "skill", "skills"))

    task_hash = hashlib.md5(args.task.encode("utf-8")).hexdigest()[:16]
    logger.info(f"[Playback] Task hash: {task_hash}")

    file_path = os.path.join(args.memory_dir, f"{task_hash}.json")
    session = ToolRecorder.load_from_file(file_path)

    if not session:
        logger.warning(
            f"[Playback] No recording found for task hash: {task_hash}, falling back to normal execution mode"
        )
        logger.info(f"[Playback] Looked path: {file_path}")
        if not config.decision_base_url or not config.decision_model_name:
            logger.error("Error: Decision model not configured. Cannot fall back to normal execution.")
            return f"Error: 未找到录制文件且决策模型未配置 (task_hash: {task_hash})"
        return await decision_cli(args, config)

    logger.info(f"[Playback] Loaded: {session.task} ({session.total_calls} calls)")

    report_generator = ReportGenerator(session.task, f"playback_{session.task_hash}", output_dir=args.report_dir)

    hdc_device = HDCDevice(args.device, args.ip, args.port, report_generator=report_generator, config=config)

    verify_agent = VerifyAgent(report_generator, config, hdc_device)
    agent_registry.set_verify_agent(verify_agent)

    # Create planner agent for replanning on failure
    planner_agent = None
    try:
        planner_agent = create_planner_agent(config, hdc_device, report_generator)
        logger.info("[Playback] Planner agent initialized for replanning")
    except Exception as e:
        logger.warning(f"[Playback] Planner agent not initialized: {e}")

    player = ToolPlayer(
        device=hdc_device,
        report_generator=report_generator,
        executor_agent=agent_registry.get_executor_agent(),
        verify_agent=verify_agent,
        planner_agent=planner_agent,
        config=config,
        replan_hooks_factory=lambda d, s, r, rec: DecisionHooks(d, s, r, rec),
        replan_input_filter_factory=create_session_input_filter,
    )

    if not player.load_record(os.path.join(args.memory_dir, f"{session.task_hash}.json")):
        logger.error("[Playback] Failed to load recording for playback")
        return

    logger.info("[Playback] Starting playback...")

    report_generator.task_start()

    try:
        # 绑定用例运行标识（UUID 短码）到日志上下文，开始行输出与用例名的映射
        case_id = uuid.uuid4().hex[:8]
        case_name = getattr(args, "task_name", "") or f"playback_{session.task_hash}"
        with case_log_scope(case_id):
            logger.info(f"用例标识 {case_id}: {case_name}")
            result = await player.play_async()

        logger.info("\n" + "=" * 60)
        logger.info("Playback Summary")
        logger.info("=" * 60)

        if result.get("timeout"):
            logger.info(f"Task: {result.get('task', 'Unknown')}")
            logger.info("Status: Timeout")
            message = result.get("message", "")
            logger.info(f"Message: {message}")
            logger.info(f"Step Count: {result.get('step_count', 0)}")
            logger.info(f"Elapsed Time: {result.get('elapsed_seconds', 0)}")
            task_result = f"Error: 回放超时, {message}"
        elif result.get("replan_triggered"):
            logger.info(f"Task: {result.get('task', 'Unknown')}")
            logger.info("Status: Replan Triggered")
            logger.info(f"Message: {result.get('message', '')}")
            task_result = ""
            if player.last_playback_results:
                task_result = player.last_playback_results[-1].get("playback_result", "")
            if not task_result:
                failure_info = result.get("failure_info", {})
                failure_reason = failure_info.get("failure_reason", "Unknown")
                logger.info(f"Failure Reason: {failure_reason}")
                logger.info(f"Failure Step: {failure_info.get('failure_step', 0)}")
                task_result = f"Error: 回放中断, 触发重新规划, {failure_reason}"
        else:
            logger.info(f"Task: {result.get('task', 'Unknown')}")
            logger.info(f"Hash: {result.get('task_hash', 'Unknown')}")
            total_calls = result.get("total_calls", 0)
            successful_calls = result.get("successful_calls", 0)
            logger.info(f"Total Calls: {total_calls}")
            logger.info(f"Successful: {successful_calls}")
            logger.info(f"Failed: {result.get('failed_calls', 0)}")
            logger.info(f"Duration: {result.get('duration_seconds', 0):.2f}s")
            logger.info("=" * 60)
            if result.get("results"):
                logger.info("\nDetailed Results:")
                for r in result["results"]:
                    status = "[OK]" if r.get("success") else "[FAIL]"
                    logger.info(f"  {status} #{r.get('order')} {r.get('tool_name')}")
                    if not r.get("success"):
                        logger.info(f"      Error: {r.get('error', 'Unknown error')}")

            logger.info("\n" + "=" * 60)
            logger.info("Task Result Judgment")
            logger.info("=" * 60)
            logger.info("Requesting AI judgment...")

            try:
                judge_result = await player.judge_result(config)
                judge_reason = judge_result.get("reason", "Unknown")
                model_used = judge_result.get("model_used", "Unknown")
                logger.info(f"\nJudge Result:\n{judge_reason}")
                logger.info(f"\nModel: {model_used}")

                if judge_result.get("pass"):
                    task_result = (
                        f"任务结果: 通过\n"
                        f"执行摘要: {successful_calls}/{total_calls} 步骤成功\n"
                        f"详细原因: {judge_reason}\n"
                        f"评判模型: {model_used}"
                    )
                elif judge_result["fail"]:
                    task_result = (
                        f"任务结果: 不通过\n"
                        f"执行摘要: {successful_calls}/{total_calls} 步骤成功\n"
                        f"失败原因: {judge_reason}\n"
                        f"评判模型: {model_used}"
                    )
                else:
                    task_result = f"回放完成: {successful_calls}/{total_calls} 成功\n评判结果: {judge_reason}"
            except Exception as e:
                logger.warning(f"[Playback] Judge request failed: {e}")
                task_result = (
                    f"回放完成: {successful_calls}/{total_calls} 成功\n错误信息: 无法获取 AI 评判结果 ({str(e)})"
                )
                logger.error(f"\nJudge Error: {e}")

    except Exception as e:
        logger.exception(f"[Playback] Error during playback: {e}")
        task_result = f"回放失败: {e}"

    finally:
        hdc_device.teardown()
        try:
            report_generator.task_end(task_result=task_result)
        except Exception as e:
            logger.exception(f"Generate report error {e}")

    return task_result


async def main():
    parser = argparse.ArgumentParser(description="AutoGLM Layered Agent CLI")
    parser.add_argument("--device", default=None, help="Device serial number (e.g., emulator-5554)")
    parser.add_argument("--ip", default="127.0.0.1", help="Device ip")
    parser.add_argument("--port", default=8710, help="Device port")
    parser.add_argument("--task", help="Task description")
    parser.add_argument("--report-dir", default=None, help="Directory to save execution reports")
    parser.add_argument(
        "--task-name", default=None, help="Test case name. If not provided, defaults to report-dir name."
    )
    parser.add_argument(
        "--playback", action="store_true", help="Enable playback mode, automatically finds recording based on task hash"
    )
    parser.add_argument("--memory-dir", default="memory", help="Directory for recordings")
    parser.add_argument("--task-file", help="MD格式测试用例文件路径，批量执行多个任务")
    parser.add_argument(
        "--xmind-output",
        default=None,
        help="xmind 转换后的 md 输出目录，未指定则在 xmind 同目录生成同名 md",
    )
    parser.add_argument("--force-overwrite", action="store_true", help="强制重新转换 xmind（即使已存在对应 md 也覆盖）")
    parser.add_argument("--app-name", default=None, help="被测应用名称（如 抖音）；使用 --task-file 批量执行时为必填")
    # ===== 平台链路兼容桥（AutoTest.batch 传入；新架构原生无此二参） =====
    parser.add_argument("--config", default=None, help="平台覆盖配置文件路径（autotest_config.override.yaml）")
    parser.add_argument("--app-package", default=None, dest="app_package", help="被测应用包名（batch.py 传入，用于执行前预启动应用）")
    parser.add_argument(
        "--task-timeout", type=int, default=None, dest="task_timeout",
        help="任务级超时（秒），覆盖 config.yaml agent.task_timeout；"
             "多设备段执行由编排层传入剩余预算，使内部优雅取消先于外层硬杀",
    )
    args = parser.parse_args()

    if args.report_dir:
        run_dir = datetime.datetime.now().strftime("%Y-%m-%d-%H-%M-%S")
        for i in range(1000):
            candidate = os.path.join(args.report_dir, run_dir + (f"-{i}" if i else ""))
            try:
                os.makedirs(candidate, exist_ok=False)
                args.report_dir = candidate
                break
            except FileExistsError:
                continue
        else:
            print(f"无法创建唯一的报告目录 {args.report_dir}", file=sys.stderr)
            return
        log_file = os.path.join(args.report_dir, "agent.log")
    else:
        log_file = None

    # 平台通过 --config 传入覆盖配置；未传则加载默认 config/config.yaml(+config.local.yaml)
    config_manager.load_file_config(args.config)
    config = config_manager.get_effective_config()

    # 段级预算覆盖：多设备编排传入剩余预算，覆盖默认 task_timeout
    if args.task_timeout:
        config.task_timeout = args.task_timeout
        logger.info(f"[bridge] task_timeout override: {args.task_timeout}s")

    configure_logger(console_level="DEBUG" if config.verbose else "INFO", log_file=log_file)
    if args.task_file:
        if not (args.app_name and args.app_name.strip()):
            logger.error(
                "使用 --task-file 批量执行时，必须传入非空的 --app-name（被测应用名称），用于停止对应应用及用例步骤1"
            )
            return
        args.app_name = args.app_name.strip()
        # 若输入为 xmind，先转换为标准 md（复用现有 ai 模型与技能），再批量执行
        from testcase_preprocessor.pipeline import ensure_task_file

        try:
            task_file = await ensure_task_file(
                args.task_file,
                config,
                project_root=os.path.dirname(os.path.abspath(__file__)),
                output=args.xmind_output,
                force_overwrite=args.force_overwrite,
                app_name=args.app_name,
            )
        except Exception as e:
            logger.error(f"xmind 预处理失败: {e}")
            return

        args.task_file = task_file
        await run_batch(args, config, decision_cli, playback_cli)
        return

    else:
        if args.playback:
            if args.device:
                logger.info(f"Initializing Executor for device: {args.device}...")
            else:
                logger.info("Initializing Executor for random devices...")

            await playback_cli(args, config)
        else:
            if not args.task:
                logger.error("Error: --task is required in normal mode")
                return

            if not config.decision_base_url or not config.decision_model_name:
                logger.error("Error: Decision model not configured. Please check config.yaml or env vars.")
                return

            if args.device:
                logger.info(f"Initializing Executor for device: {args.device}...")
            else:
                logger.info("Initializing Executor for random devices...")

            await decision_cli(args, config)

        logger.info("\n" + format_model_call_summary())


if __name__ == "__main__":
    asyncio.run(main())
