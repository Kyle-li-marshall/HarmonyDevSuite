import asyncio
import os
import json
import shutil
import subprocess
from typing import Any, Optional

from agents import Agent, Runner, RunConfig, RunErrorHandlers, ModelSettings
from agents.memory import SQLiteSession
from AutoTest.models import CustomOpenAIChatCompletionsModel
from openai import AsyncOpenAI, AsyncAzureOpenAI
from openai.types.responses import ResponseReasoningItem, ResponseFunctionToolCall

from AutoTest.config import AppConfig
from AutoTest.logger import logger
from AutoTest.reporter import ReportGenerator, ReportEvent, EventType
from AutoTest.utils.utils import normalize_coord
from AutoTest.apirec.client_factory import create_llm_client
from AutoTest.apirec.source import RecordingSource

from .hooks import SingleAgentHooks
from .prompt_loader import SINGLE_AGENT_PROMPT, load_prompt
from .mcp import create_adapter_from_device_info
from .mcp.local_tools import wait, load_skill


_current_report_generator: ReportGenerator = None


def _find_hdc_path() -> str:
    env_path = os.environ.get("HDC_PATH")
    if env_path and os.path.isfile(env_path):
        return env_path
    path_candidate = shutil.which("hdc")
    if path_candidate and os.path.isfile(path_candidate):
        return path_candidate
    default_path = "/Applications/DevEco-Studio.app/Contents/sdk/default/openharmony/toolchains/hdc"
    if os.path.isfile(default_path):
        return default_path
    return ""


def _start_harmony_app_with_hdc(bundle_name: str, ability_name: str, device_sn: str | None = None) -> str:
    hdc_path = _find_hdc_path()
    if not hdc_path:
        return "hdc not found"

    cmd = [hdc_path]
    if device_sn:
        cmd.extend(["-t", device_sn])
    cmd.extend(["shell", "aa", "start", "-b", bundle_name, "-a", ability_name])
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    output = "\n".join(part for part in (result.stdout.strip(), result.stderr.strip()) if part)
    return f"returncode={result.returncode} output={output}"


def model_supports_image_input(model_name: str) -> bool:
    lower_name = (model_name or "").lower()
    vision_markers = ("vl", "vision", "omni", "gui", "ui", "doubao", "seed")
    openai_vision_prefixes = ("gpt-4.1", "gpt-4o", "gpt-5", "o3", "o4")
    return (
        any(marker in lower_name for marker in vision_markers)
        or lower_name.startswith(openai_vision_prefixes)
    )


def extract_verdict_from_reasoning(result) -> str:
    for response in reversed(result.raw_responses):
        for item in reversed(response.output):
            if isinstance(item, ResponseReasoningItem):
                for summary in item.summary:
                    if hasattr(summary, 'text') and summary.text:
                        if "任务结果" in summary.text:
                            return summary.text
                if hasattr(item, 'content') and isinstance(item.content, list):
                    for content in reversed(item.content):
                        if hasattr(content, 'text') and content.text:
                            if "任务结果" in content.text:
                                return content.text
    return ""


def get_current_report_generator() -> ReportGenerator:
    return _current_report_generator


def create_client(config: AppConfig, run_id: Optional[str] = None, report_dir: Optional[str] = None):
    return create_llm_client(
        config=config,
        source=RecordingSource.SINGLE_AGENT.value,
        sync=False,
        run_id=run_id,
        report_dir=report_dir,
    )


async def single_agent_chat(args, config: AppConfig, prompt_version: Optional[str] = None):
    """
    执行 Single Agent 对话
    
    Args:
        args: 命令行参数
        config: 应用配置（通过 dataclasses.replace 克隆，不要修改单例）
        prompt_version: 可选的提示词版本覆盖（如 "v1.0"），为 None 时使用默认版本
    """
    global _current_report_generator
    
    report_generator = ReportGenerator(output_dir=args.report_dir)
    report_generator.set_task(args.task)
    report_generator.set_test_case(args.task_name)
    report_generator.initialize_report_dir()
    
    _current_report_generator = report_generator
    
    device_sn = args.device if args.device else config.device_sn
    ip = args.ip if args.ip else config.ip
    port = args.port if args.port else config.port
    
    logger.info(f"Initializing SingleAgent ({config.unified_model_name})...")
    logger.info(f"Device params: device_sn={device_sn}, ip={ip}, port={port}")
    
    run_id = getattr(args, 'run_id', None)
    client, model_settings = create_client(config, run_id=run_id, report_dir=args.report_dir)
    
    model = CustomOpenAIChatCompletionsModel(
        model=config.unified_model_name,
        openai_client=client,
    )
    
    # 任务预处理（仅在 enable_preprocess=True 时启用）
    if config.enable_preprocess:
        try:
            from AutoTest.preprocessor import split_task_async
            logger.info("启用任务预处理...")
            split_result = await split_task_async(args.task, config)
            args.task = split_result.to_prompt_text()
            logger.info(f"任务拆分完成，共 {len(split_result.steps)} 个步骤")
            
            if split_result.token_usage:
                report_generator.add_token_usage({
                    "input_tokens": split_result.token_usage.input_tokens,
                    "output_tokens": split_result.token_usage.output_tokens,
                    "total_tokens": split_result.token_usage.total_tokens,
                    "reasoning_tokens": split_result.token_usage.reasoning_tokens,
                    "cached_tokens": split_result.token_usage.cached_tokens,
                }, source="Preprocess")
        except Exception as e:
            logger.warning(f"任务预处理失败，使用原始任务: {e}")
    
    if prompt_version:
        instructions = load_prompt(prompt_version, keep_headers=True)
        logger.info(f"Using prompt version: {prompt_version}")
    else:
        instructions = SINGLE_AGENT_PROMPT
    
    logger.info(f"\nTask: {args.task}")
    logger.info("SingleAgent is thinking...")
    
    report_generator.start_task()
    
    async def max_turns_handler(handler_input):
        logger.warning("Max turns exceeded")
        return "任务结果: 不通过 (超过最大步数)"
    
    if config.debug_mode == "file":
        session_db_path = str(report_generator.report_dir / "debug_session.db")
        session = SQLiteSession("debug_session", db_path=session_db_path)
        logger.info(f"Session 落盘: {session_db_path}")
    else:
        session = SQLiteSession("debug_session", db_path=":memory:")
        logger.info("Session 内存模式")
    
    try:
        adapter = create_adapter_from_device_info(device_sn, ip, port, config)
        
        async with adapter:
            await adapter.reset()
            
            # 预启动目标应用（通过 bundle name 确保打开正确的应用）
            app_package = getattr(args, 'app_package', None)
            if app_package:
                logger.info(f"预启动目标应用: {app_package}")
                try:
                    start_payloads = [
                        {"bundle_name": app_package, "ability_name": "EntryAbility"},
                        {"bundle_name": app_package, "ability": "EntryAbility"},
                        {"bundle_name": app_package},
                    ]
                    last_result_text = ""
                    for payload in start_payloads:
                        logger.info(f"预启动参数: {payload}")
                        start_result = await adapter.call_mcp_tool(
                            "start_app",
                            payload,
                            timeout=30.0,
                        )
                        result_text = ""
                        if start_result and start_result.content:
                            content = start_result.content[0]
                            result_text = getattr(content, 'text', str(content))
                        last_result_text = result_text
                        logger.info(f"预启动结果: {result_text}")
                        lower_result = result_text.lower()
                        failed_markers = (
                            "error calling tool",
                            "failed",
                            "validation error",
                            "unexpected keyword argument",
                            "missing required argument",
                            "fail to get main ability",
                        )
                        if not any(marker in lower_result for marker in failed_markers):
                            break
                    else:
                        logger.warning(f"预启动应用可能失败: {last_result_text}")
                        if "fail to get main ability" in last_result_text.lower():
                            hdc_result = await asyncio.to_thread(
                                _start_harmony_app_with_hdc,
                                app_package,
                                "EntryAbility",
                                device_sn,
                            )
                            logger.info(f"预启动hdc fallback结果: {hdc_result}")
                except Exception as e:
                    logger.warning(f"预启动应用异常（Agent 将自行尝试启动）: {e}")
            
            agent = Agent(
                name="SingleAgent",
                instructions=instructions,
                model=model,
                mcp_servers=[adapter.mcp_server],
                tools=[],
                model_settings=model_settings,
            )
            
            error_handlers = RunErrorHandlers(max_turns=max_turns_handler)
            allow_image_input = model_supports_image_input(config.unified_model_name)
            logger.info(
                f"模型图片输入: {'enabled' if allow_image_input else 'disabled'} "
                f"({config.unified_model_name})"
            )
            hooks = SingleAgentHooks(
                adapter,
                report_generator,
                allow_image_input=allow_image_input,
            )
            task_msg = args.task
            for attempt in range(1 + config.max_result_retries):
                result = await Runner.run(
                    agent,
                    task_msg,
                    session=session,
                    max_turns=config.max_steps,
                    hooks=hooks,
                    error_handlers=error_handlers,
                    run_config=RunConfig(tracing_disabled=True),
                )
                final_output_str = str(result.final_output) if result.final_output else ""
                if not final_output_str or "任务结果" not in final_output_str:
                    reasoning_verdict = extract_verdict_from_reasoning(result)
                    if reasoning_verdict:
                        final_output_str = reasoning_verdict
                        result.final_output = reasoning_verdict
                if "任务结果" in final_output_str and ("通过" in final_output_str or "不通过" in final_output_str):
                    break
                if attempt < config.max_result_retries:
                    logger.warning(
                        f"Final output missing verdict ('通过'/'不通过'), "
                        f"retrying ({attempt + 1}/{config.max_result_retries})..."
                    )
                    task_msg = "请继续完成当前任务。如果所有步骤已执行完毕，请输出最终结果"
            
            logger.info(f"\nFinal Result: {result.final_output}")
            report_generator.end_task(str(result.final_output))
            
            # 先生成报告
            try:
                logger.info("\nGenerating reports...")
                saved_files = report_generator.save_all()
                logger.info("Reports saved:")
                for format_name, filepath in saved_files.items():
                    absolute_path = os.path.abspath(filepath).replace('\\', '/')
                    logger.info(f"  - {format_name.upper()}: file://{absolute_path}")
            except Exception as e:
                logger.exception(f"Report error: {e}")
        
    except Exception as e:
        logger.exception(f"\nError: {e}")
        report_generator.end_task(f"Error: {e}")
        
    finally:
        _current_report_generator = None
