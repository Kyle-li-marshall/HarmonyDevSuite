"""感知 → 决策 → 操作 的单步执行引擎。

provider 无关：仅依赖 :class:`~AutoTest.common.protocols.tool_executor.ToolExecutor`
协议。供 HypiumMCPAgent 与 SkillSubAgent 复用，承载工具加载、工具分发、
点击录制、DOM/视觉感知与报告输出。
"""

from collections.abc import Callable
from datetime import datetime
import json
import time
from typing import Any

from AutoTest.common.cancel_token import TaskCancelledError, current_cancel_token
from AutoTest.common.config import AgentConfig, ModelConfig, StepResult, config_manager
from AutoTest.common.logger import logger
from AutoTest.common.model_call_stats import record_model_call
from AutoTest.common.multi_model_client import build_executor_multi_client
from AutoTest.common.protocols.device_protocol import DeviceProtocol
from AutoTest.common.protocols.tool_executor import ToolExecutor
from AutoTest.common.types.reporter_types import TimeCalculate
from AutoTest.common.utils import parse_tool_arguments, retry_on_exception
from AutoTest.execution.executors.engine.action_builder import build_action_from_tool_calls
from AutoTest.execution.executors.engine.tool_builder import build_tool_definitions, dispatch_tool
from AutoTest.execution.executors.engine.xpath_saver import RecordingContext, save_click_info
from AutoTest.execution.executors.message_builder import MessageBuilder
from AutoTest.execution.perception.dom_executor import DomExecutor
from AutoTest.execution.perception.media_logger import log_model_input_media
from AutoTest.execution.perception.orchestrator import PerceptionOrchestrator, VisualDecision
from AutoTest.execution.perception.post_action_probe import (
    ProbeResult,
    append_probe_to_envelope,
    probe_after_action,
)
from AutoTest.execution.prompts.loader import load_prompt_by_key
from AutoTest.execution.tools.mcp_tools.tool_output import build_tool_output, merge_tool_envelope

# 版本由 config.yaml prompts.hypium_mcp_system.version 控制（未配置时回退 v1）
MCP_AGENT_SYSTEM_PROMPT = load_prompt_by_key("hypium_mcp_system", category="executor")
# 执行层 DOM 感知提示词，版本由 config.yaml prompts.dom_system.version 控制
DOM_SYSTEM_PROMPT = load_prompt_by_key("dom_system", category="executor")


class LLMStreamTimeoutError(RuntimeError):
    """LLM 流式生成累计时长超过上限，连接已被熔断断开。"""


class MCPExecutionEngine:
    """感知 → 决策 → 操作 的执行引擎，承载 MCP 工具加载与录制/报告。"""

    DISTANCE_THRESHOLD = 100

    def __init__(
        self,
        model_config: ModelConfig,
        agent_config: AgentConfig,
        device: DeviceProtocol,
        confirmation_callback: Callable[[str], bool] | None = None,
        thinking_callback: Callable[[str], None] | None = None,
        report_generator=None,
        tool_executor: ToolExecutor | None = None,
        extra_system_prompt: str | None = None,
        dom_system_prompt: str | None = None,
        log_tag: str = "HypiumMCPAgent",
    ):
        self.model_config = model_config
        self.agent_config = agent_config
        self.device = device
        # 日志前缀与 token 上报 source 的 agent 标识：主执行 agent 为 HypiumMCPAgent，
        # SkillSubAgent 传入 "SkillSubAgent" 以在日志/报告中区分两个共用引擎的 agent
        self._log_tag = log_tag
        self.confirmation_callback = confirmation_callback
        self._thinking_callback = thinking_callback
        self._report_generator = report_generator
        # 追加到默认 system prompt 的说明（如 SkillSubAgent 注入技能操作要求）
        self._extra_system_prompt = extra_system_prompt
        # DOM 感知专用 system prompt（如 SkillSubAgent 注入技能流程）；未传用通用 dom_system
        self._dom_system_prompt = dom_system_prompt

        if tool_executor is None:
            raise ValueError("tool_executor is required for MCPExecutionEngine")
        self._tool_executor = tool_executor

        self.openai_client = build_executor_multi_client(agent_config.execute_models, fallback=model_config)

        self._context: list[dict[str, Any]] = []
        # tool_call_id → 记录时屏幕尺寸快照：DOM 感知回灌历史时按此还原像素坐标，
        # 屏幕旋转（如小屏→全屏）后历史坐标不失真（见 dom_executor._resolve_call_screen_size）
        self._tool_call_screen_sizes: dict[str, tuple[int, int]] = {}
        self._screenshot: list[str] = []
        self._step_count = 0
        self._is_running = False
        self._current_screenshot = None
        self._history = []
        # 动作后即时取证开关（AgentConfig 未配置时默认开启，兼容 SimpleNamespace 测试配置）
        self._post_action_probe = getattr(agent_config, "post_action_probe", True)
        # 步内收集的取证证据（步初清空，do_end 随步骤落盘供 verify 读取）
        self._step_probes: list[ProbeResult] = []

        self._tools = build_tool_definitions(self._tool_executor)

        self._current_layout_data = None
        self._current_task = ""  # 当前任务文本，用于判定搜索框/输入框场景

        self._dom_executor = DomExecutor(
            self.agent_config.dom_models,
            self.agent_config.dom_node_min_count,
            self.model_config.model_name,
            self.model_config.base_url,
            self.model_config.api_key,
            self.device,
            dom_system_prompt or DOM_SYSTEM_PROMPT,
            self._report_generator,
            tools=self._tools,
            log_tag=log_tag,
        )
        # 感知编排器：visual_decider/action_builder 以回调注入，orchestrator 不持有引擎状态
        self._perception = PerceptionOrchestrator(
            dom_executor=self._dom_executor,
            visual_decider=self._decide_visual,
            action_builder=lambda tool_calls: build_action_from_tool_calls(tool_calls, self._current_screenshot),
            log_tag=log_tag,
        )

    def _record_click_cache(self, tool_name: str, args: dict) -> None:
        """Save click info and xpath to agent_registry for later use in recording."""
        save_click_info(
            RecordingContext(
                current_screenshot=self._current_screenshot,
                current_layout_data=self._current_layout_data,
                current_task=self._current_task,
                distance_threshold=self.DISTANCE_THRESHOLD,
                log_tag=self._log_tag,
            ),
            tool_name,
            args,
        )

    def _execute_tool(self, name: str, arguments: str) -> str:
        """Execute a HypiumMCP tool or custom tool by name with JSON arguments."""
        try:
            args = json.loads(arguments)
        except json.JSONDecodeError:
            logger.warning(f"解析工具参数失败：{arguments}")
            return build_tool_output(name, success=False, error="Invalid JSON arguments")

        log = args.pop("log", None)
        target_text = args.pop("target_text", "")
        cache_args = dict(args)
        if target_text:
            cache_args["target_text"] = target_text
        if log:
            cache_args["log"] = log

        output, success = dispatch_tool(self._tool_executor, name, args)
        self._record_click_cache(name, cache_args)
        envelope = merge_tool_envelope(name, output, success)
        # 动作成功后即时取证：捕捉瞬时反馈（toast 等），diff 结论拼进 tool result 回灌给模型
        if success and self._post_action_probe:
            probe = probe_after_action(self.device, self._current_layout_data, name)
            if probe is not None:
                envelope = append_probe_to_envelope(envelope, probe.conclusion)
                self._step_probes.append(probe)
        return envelope

    def run(self, task: str) -> str:
        """Run the engine to complete the given task."""
        self._context = []
        self._tool_call_screen_sizes = {}
        self._step_count = 0
        self._is_running = True
        # 记录当前任务文本，供 _save_click_xpath 判定搜索框/输入框场景
        self._current_task = task or ""
        # 动作清单同步清空：锚定注入依赖其与本次 run 一致，防止跨任务残留
        self._history = []

        try:
            result = self._execute_step(task, is_first=True)

            if result.finished:
                return result.message or "Task completed"

            while self._step_count < self.agent_config.max_steps and self._is_running:
                # 步间检查点：用例已取消（超时/异常终止）则立即结束
                if (token := current_cancel_token()) is not None:
                    token.raise_if_cancelled()
                result = self._execute_step(is_first=False)
                if result.finished:
                    return result.message or "Task completed"

            return "Max steps reached"
        finally:
            self._is_running = False

    def reset(self) -> None:
        """Reset the engine internal state."""
        self._context = []
        self._tool_call_screen_sizes = {}
        self._screenshot = []
        self._step_count = 0
        self._is_running = False
        self._current_screenshot = None
        self._history = []
        self._current_task = ""

    @retry_on_exception(max_retries=2, no_retry=(TaskCancelledError, LLMStreamTimeoutError))
    def _stream_request(
        self,
        messages: list[dict[str, Any]],
        on_thinking_chunk: Callable[[str], None] | None = None,
    ) -> tuple[str, str]:
        """Stream LLM request with tool support."""
        logger.info(f"[{self._log_tag}] Calling model: {self.model_config.model_name}")
        # 模型调用前打印本次传入的最新截图/布局树文件名
        log_model_input_media(self._current_screenshot, self._report_generator)
        cancel_token = current_cancel_token()
        # 请求前预检：已取消（如用例超时后重试）则直接抛出，不再发出无效请求
        if cancel_token is not None:
            cancel_token.raise_if_cancelled()
        stream = self.openai_client.chat.completions.create(
            messages=messages,
            model=self.model_config.model_name,
            max_tokens=self.model_config.max_tokens,
            temperature=self.model_config.temperature,
            top_p=self.model_config.top_p,
            frequency_penalty=self.model_config.frequency_penalty,
            extra_body=self.model_config.extra_body,
            tools=self._tools if self._tools else None,
            stream=True,
            stream_options={"include_usage": True},
        )

        raw_content = ""
        thinking_buffer = ""
        tool_calls_by_index: dict[int, dict[str, Any]] = {}
        stream_timeout = config_manager.get_effective_config().llm_stream_timeout
        stream_start = time.monotonic()

        for chunk in stream:
            # 检查点1：用例已取消，立即断流退出（不重试）
            if cancel_token is not None and cancel_token.cancelled:
                stream.close()
                cancel_token.raise_if_cancelled()
            # 检查点2：流式累计时长熔断，防模型无限纠结生成
            if stream_timeout > 0 and time.monotonic() - stream_start > stream_timeout:
                stream.close()
                raise LLMStreamTimeoutError(f"LLM 流式生成超过 {stream_timeout}s 上限，已熔断断开")

            if chunk.usage:
                if self._report_generator:
                    self._report_generator.token_usage(
                        usage={
                            "input_tokens": chunk.usage.prompt_tokens,
                            "output_tokens": chunk.usage.completion_tokens,
                            "total_tokens": chunk.usage.total_tokens,
                        },
                        source=self._log_tag,
                    )
                continue

            if len(chunk.choices) == 0:
                continue

            delta = chunk.choices[0].delta

            if hasattr(delta, "reasoning_content") and delta.reasoning_content:
                thinking_buffer += delta.reasoning_content
                if on_thinking_chunk:
                    on_thinking_chunk(delta.reasoning_content)

            if delta.content is not None:
                content = delta.content
                raw_content += content
                if not thinking_buffer and on_thinking_chunk:
                    on_thinking_chunk(content)

            if hasattr(delta, "tool_calls") and delta.tool_calls:
                for tc in delta.tool_calls:
                    index = tc.index if hasattr(tc, "index") else 0

                    if index not in tool_calls_by_index:
                        tool_calls_by_index[index] = {
                            "id": "",
                            "type": "function",
                            "function": {"name": "", "arguments": ""},
                        }

                    if hasattr(tc, "id") and tc.id:
                        tool_calls_by_index[index]["id"] = tc.id

                    if hasattr(tc, "function") and tc.function:
                        if hasattr(tc.function, "name") and tc.function.name:
                            tool_calls_by_index[index]["function"]["name"] += tc.function.name
                        if hasattr(tc.function, "arguments") and tc.function.arguments:
                            tool_calls_by_index[index]["function"]["arguments"] += tc.function.arguments

        tool_calls_list = list(tool_calls_by_index.values())
        self._pending_tool_calls = tool_calls_list if tool_calls_list else None

        return thinking_buffer, raw_content

    @retry_on_exception(max_retries=2, no_retry=(TaskCancelledError, LLMStreamTimeoutError))
    def _decide_visual(self) -> VisualDecision:
        """视觉 LLM 调用（含重试）；action 构建移交给 orchestrator 的 action_builder。"""
        callback = self._thinking_callback
        if callback is None and self.agent_config.verbose:

            def print_chunk(chunk: str) -> None:
                print(chunk, end="", flush=True)

            callback = print_chunk

        llm_start_time = datetime.now()
        self._pending_tool_calls = None
        thinking, raw_content = self._stream_request(self._context, on_thinking_chunk=callback)

        llm_end_time = datetime.now()
        llm_duration = (llm_end_time - llm_start_time).total_seconds()
        llm_duration_str = f"{llm_duration:.2f}s"
        record_model_call(llm_duration)

        logger.info(f"[{self._log_tag}] Thinking (Duration: {llm_duration_str}): {thinking}")
        logger.info(f"[{self._log_tag}] raw_content: {raw_content}")
        logger.info(f"[{self._log_tag}] pending_tool_calls: {self._pending_tool_calls}")

        return VisualDecision(
            llm_start_time=llm_start_time,
            llm_end_time=llm_end_time,
            thinking=thinking,
            raw_content=raw_content,
            tool_calls=self._pending_tool_calls,
        )

    def _build_task_restate(self) -> str:
        """构造任务锚定文本：指令原文 + 已执行动作清单。

        只陈述中性事实、不含停止/继续指令——是否该停由 system prompt
        的边界规则判定（如 hypium_mcp_system_v3 的指令类型分类），
        避免与 SkillSubAgent 的多步全权执行语义冲突。
        """
        parts = [f"** 当前任务 **\n{self._current_task}"]
        if self._history:
            parts.append("** 已执行动作 **\n" + "\n".join(self._history))
        return "\n\n".join(parts)

    def _execute_step(self, user_prompt: str | None = None, is_first: bool = False) -> StepResult:
        """Execute a single step of the agent's task."""
        self._step_count += 1
        self._step_probes = []
        if self._report_generator:
            self._report_generator.execute_agent_step_start(step_count=self._step_count)

        self._current_screenshot = self.device.get_screenshot(save_to_report=True)
        self._screenshot.append(self._current_screenshot.screenshot_path)
        self._current_layout_data = getattr(self._current_screenshot, "layout_data", None)
        if self._current_layout_data:
            logger.info(f"[{self._log_tag}] Saved layout_data: {len(self._current_layout_data)} chars")
        else:
            logger.warning(f"[{self._log_tag}] No layout_data available in screenshot")
        current_app = self.device.get_current_app()

        # 感知编排第一段：dom mode 预决策（须在本步上下文 append 前，history 为前快照）
        dom_result = None
        perception_mode = config_manager.get_effective_config().perception_mode

        if perception_mode == "dom":
            dom_result = self._perception.pre_step_dom(
                self._current_layout_data,
                self._current_screenshot,
                self._step_count,
                task=self._current_task,
                history=list(self._context),
                screen_sizes=self._tool_call_screen_sizes,
            )

        if is_first:
            system_prompt = self.agent_config.system_prompt or MCP_AGENT_SYSTEM_PROMPT
            if self._extra_system_prompt:
                system_prompt = f"{system_prompt}\n\n{self._extra_system_prompt}"
            self._context.append(MessageBuilder.create_system_message(system_prompt))

            screen_info = MessageBuilder.build_screen_info(current_app)
            text_content = f"{user_prompt}\n\n{screen_info}"

            self._context.append(
                MessageBuilder.create_user_message(text=text_content, image_base64=self._current_screenshot.base64_data)
            )
        else:
            # 不注入屏幕分辨率：像素数值会诱导模型输出像素坐标而非 0-1000 相对坐标
            screen_info = MessageBuilder.build_screen_info(current_app)
            text_content = f"** Screen Info **\n\n{screen_info}"
            # 任务锚定：reasoning 模型 thinking 不回灌 context，第 2 步起唯一新增信息是新截图，
            # 模型易被新页面内容带偏而"看屏幕推测意图"越界续操；每轮重申指令原文与已执行动作
            if getattr(self.agent_config, "restate_task_per_step", True) and self._current_task:
                text_content = f"{self._build_task_restate()}\n\n{text_content}"

            self._context.append(
                MessageBuilder.create_user_message(text=text_content, image_base64=self._current_screenshot.base64_data)
            )

        # 感知编排第二段：三模式分派（须在本步上下文 append 后，降级 DOM 用后快照）
        try:
            outcome = self._perception.dispatch(
                perception_mode,
                dom_result,
                self._current_layout_data,
                self._current_screenshot,
                self._step_count,
                task=self._current_task,
                history=list(self._context),
                screen_sizes=self._tool_call_screen_sizes,
            )
        except (TaskCancelledError, LLMStreamTimeoutError) as e:
            # 用例取消/流式熔断均为预期终止路径：仅留一条简要日志，不打堆栈
            logger.info(f"[{self._log_tag}] 执行已终止: {e}")
            return StepResult(
                success=False,
                finished=True,
                action=None,
                thinking="",
                message=str(e),
            )
        except Exception as e:
            logger.exception(e)
            return StepResult(
                success=False,
                finished=True,
                action=None,
                thinking="",
                message=f"Model error: {e}",
            )

        self._pending_tool_calls = outcome.tool_calls
        llm_start_time = outcome.llm_start_time
        llm_end_time = outcome.llm_end_time
        thinking = outcome.thinking
        raw_content = outcome.raw_content
        action = outcome.action

        if action.get("log", ""):
            log = action.get("log")
        elif self._pending_tool_calls:
            log = user_prompt
            action["log"] = log
        else:
            action = {"_metadata": "finish", "message": raw_content}
            log = raw_content

        self._history.append(f"{len(self._history) + 1}、{log}")

        time_calculate = TimeCalculate(llm_start_time, llm_end_time)
        if self._report_generator:
            self._report_generator.execute_agent_do_start(
                time_calculate=time_calculate,
                thinking=thinking,
                screenshot=self._current_screenshot,
                action=action,
                step_count=self._step_count,
                is_black_screen=outcome.black_screen,
            )

        self._manage_history_images(getattr(self.agent_config, "max_history_image", 2))

        self._context.append(MessageBuilder.create_assistant_message(raw_content))

        action_start_time = datetime.now()
        tool_results = []
        action_result = {"success": True, "message": "", "should_finish": False}

        if self._pending_tool_calls:
            for tc in self._pending_tool_calls:
                tool_call_id = tc.get("id", f"call_{len(self._context)}")
                tool_name = tc.get("function", {}).get("name", "unknown")
                tool_args_str = tc.get("function", {}).get("arguments", "{}")

                # 记录该 tool_call 归一化坐标的屏幕基准：历史坐标是按本步截图尺寸换算的，
                # DOM 感知回灌时按此快照还原像素，屏幕旋转后不失真（id 缺失时跳过，回退当前尺寸）
                if tool_call_id and self._current_screenshot is not None:
                    self._tool_call_screen_sizes[tool_call_id] = (
                        self._current_screenshot.width,
                        self._current_screenshot.height,
                    )

                tool_args = parse_tool_arguments(tool_args_str)
                if tool_args is None:
                    # 解析失败（含轻量修复）：保留原始串，由 _execute_tool
                    # 反馈 Invalid JSON arguments 供模型自我纠正
                    logger.warning(f"[{self._log_tag}] tool args 解析失败: {tool_name} args: {tool_args_str}")
                else:
                    tool_args_str = json.dumps(tool_args, ensure_ascii=False)

                logger.info(
                    f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]}] "
                    f"Tool Call: {tool_name} args: {tool_args_str}"
                )

                self._context.append(MessageBuilder.create_tool_call_message(tool_call_id, tool_name, tool_args_str))

                tool_result = self._execute_tool(tool_name, tool_args_str)
                tool_results.append({"name": tool_name, "result": tool_result})
                action_result["message"] = tool_result

                self._context.append(MessageBuilder.create_tool_result_message(tool_call_id, tool_name, tool_result))

        action_end_time = datetime.now()
        action_time_calculate = TimeCalculate(action_start_time, action_end_time)

        if self._report_generator:
            post_screenshot = self.device.get_screenshot(save_to_report=True)

            self._report_generator.execute_agent_do_end(
                time_calculate=action_time_calculate,
                screenshot=post_screenshot,
                result=type("obj", (object,), action_result),
                step_count=self._step_count,
                post_action_probes=self._step_probes,
            )

            self._report_generator.execute_agent_step_end()

        if not self._pending_tool_calls:
            finished = True
            action_result["message"] = raw_content
        else:
            finished = "finish" in raw_content.lower() or action_result.get("should_finish", False)

        return StepResult(
            success=action_result.get("success", True),
            finished=finished,
            action=action,
            thinking=thinking,
            message=action_result.get("message", ""),
        )

    def _manage_history_images(self, keep_count: int):
        """Keep only the last `keep_count` images in the context."""
        if keep_count < 0:
            return

        image_msg_indices = []
        for i, msg in enumerate(self._context):
            if msg["role"] == "user" and isinstance(msg["content"], list):
                has_image = any(item.get("type") == "image_url" for item in msg["content"])
                if has_image:
                    image_msg_indices.append(i)

        if len(image_msg_indices) > keep_count:
            if keep_count == 0:
                indices_to_prune = image_msg_indices
            else:
                indices_to_prune = image_msg_indices[:-keep_count]

            for idx in indices_to_prune:
                self._context[idx] = MessageBuilder.remove_images_from_message(self._context[idx])

    @property
    def step_count(self) -> int:
        """Get the current step count."""
        return self._step_count

    @property
    def screenshot(self) -> list[Any]:
        """Get the list of screenshots taken during execution."""
        return self._screenshot.copy()

    @property
    def context(self) -> list[dict[str, Any]]:
        """Get the current conversation context (messages)."""
        return self._context.copy()

    @property
    def is_running(self) -> bool:
        """Check if the engine is currently running a task."""
        return self._is_running

    @property
    def history(self) -> list[str]:
        """Get the execution history."""
        return self._history.copy()
