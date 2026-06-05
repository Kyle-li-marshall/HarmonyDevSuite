import json
import time
from typing import Any, Callable, Optional, List

import openai
from openai import OpenAI

from AutoTest.actions import ActionHandler, ActionResult
from AutoTest.config import AgentConfig, ModelConfig, StepResult
from AutoTest.devices.device_protocol import DeviceProtocol
from AutoTest.logger import logger
from AutoTest.reporter import ReportEvent, EventType
from .i18n import get_messages
from .mcp_prompts import MCP_SYSTEM_PROMPT
from .message_builder import MessageBuilder
from .parser import MaiUiParser
from .prompts_zh import SYSTEM_PROMPT as SYSTEM_PROMPT_ZH
from .simple_reporter import SimpleReporter
from .utils import wait_if_not_exceed
from ..agents_factory import AgentFactory
from ..base_agent import BaseAgent


def get_system_prompt(lang: str = "cn", mode: str = None) -> str:
    if mode == "mcp":
        return MCP_SYSTEM_PROMPT
    return SYSTEM_PROMPT_ZH


@AgentFactory.register("mai-ui")
class MaiUiAgent(BaseAgent):
    def __init__(
            self,
            model_config: ModelConfig,
            agent_config: AgentConfig,
            device: DeviceProtocol,
            confirmation_callback: Callable[[str], bool] | None = None,
            takeover_callback: Callable[[str], None] | None = None,
            thinking_callback: Callable[[str], None] | None = None,
            report_generator=None,
    ):
        if report_generator is None:
            report_generator = SimpleReporter()
        super().__init__(
            model_config=model_config,
            agent_config=agent_config,
            device=device,
            confirmation_callback=confirmation_callback,
            thinking_callback=thinking_callback,
            report_generator=report_generator
        )

        self.openai_client = OpenAI(
            base_url=model_config.base_url,
            api_key=model_config.api_key,
            timeout=model_config.timeout,
        )

        self.action_handler = ActionHandler(
            device=self.device,
            confirmation_callback=confirmation_callback,
            takeover_callback=takeover_callback,
        )

        self._context: list[dict[str, Any]] = []
        self._screenshot: list[str] = []
        self._step_count = 0
        self._is_running = False
        self.parser = MaiUiParser()

    def run(self, task: str):
        self._reset_execution_state()

        try:
            result = self._execute_step(task, is_first=True)
            if result.finished:
                return result.message or "Task completed"

            if result.success:
                return "step success"
            while self._should_continue():
                result = self._execute_step(is_first=False)
                if result.finished:
                    return result.message or "Task completed"

            return "Max steps reached"
        except Exception as e:
            logger.error(f"{e}", exc_info=e)
        finally:
            self._is_running = False

    def _reset_execution_state(self):
        """Reset the execution state for a new task."""
        self._context = []
        self._step_count = 0
        self._is_running = True

    def _should_continue(self):
        """Check if the agent should continue executing."""
        return self._step_count < self.agent_config.max_steps and self._is_running

    def step(self, task: str | None = None) -> StepResult:
        is_first = len(self._context) == 0

        if is_first and not task:
            raise ValueError("Task is required for the first step")

        return self._execute_step(task, is_first)

    def reset(self) -> None:
        self._context = []
        self._screenshot = []
        self._step_count = 0
        self._is_running = False

    def abort(self) -> None:
        self._is_running = False
        logger.info("Agent aborted by user")

    def _create_completion_stream(self, messages, tools):
        """Create and return the OpenAI completion stream."""
        return self.openai_client.chat.completions.create(
            messages=messages,  # type: ignore[arg-type]
            model=self.model_config.model_name,
            max_tokens=self.model_config.max_tokens,
            temperature=self.model_config.temperature,
            top_p=self.model_config.top_p,
            frequency_penalty=self.model_config.frequency_penalty,
            extra_body=self.model_config.extra_body,
            stream=True,
            tools=openai.Omit() if not tools else tools,
        )

    def parse_output(self, content):
        if self.agent_config.json_output:
            output = json.dumps({
                'tag': 'Thinking',
                'message': content,
            })
        else:
            output = content
        return output

    def _process_stream_response(self, stream):
        """Process the streaming response from the LLM."""
        raw_content = ""

        line_content = ""
        for chunk in stream:
            if len(chunk.choices) == 0:
                continue

            delta = chunk.choices[0].delta
            raw_content += delta.content
            line_content += delta.content
            if "\n" in delta.content:
                strs = line_content.split("\n")
                if self.agent_config.verbose:
                    print(self.parse_output(strs[0].strip('```')), end="\n", flush=True)
                line_content = strs[1]

        if self.agent_config.verbose and line_content:
            print(self.parse_output(line_content.strip('```')), end="\n", flush=True)

        return raw_content

    def _get_tools_list_for_llm(self):
        """Get MCP tools list formatted for LLM consumption."""
        mcp_tools_result = self.device.list_tools()
        openai_tools = [
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description,
                    "parameters": t.input_schema
                }
            }
            for t in mcp_tools_result
        ]
        return "\n".join(json.dumps(item, ensure_ascii=False) for item in openai_tools)

    def _capture_step_state(self):
        """Capture screenshot and current app state for the current step."""
        screenshot = self.device.get_screenshot(save_to_report=True)
        self._screenshot.append(screenshot.screenshot_path)
        current_app = self.device.get_current_app()
        return screenshot, current_app

    def _prepare_first_step_messages(self, user_prompt, current_app, screenshot, mcp_tool_str):
        """Prepare messages for the first step of execution."""
        system_prompt = self.agent_config.system_prompt
        if system_prompt is None:
            system_prompt = get_system_prompt(self.agent_config.lang, self.agent_config.mode)
        system_prompt += mcp_tool_str
        self._context.append(MessageBuilder.create_system_message(system_prompt))
        screen_info = MessageBuilder.build_screen_info(current_app)
        text_content = f"{user_prompt}\n\n{screen_info}"
        self._context.append(
            MessageBuilder.create_user_message(text=text_content, image_base64=screenshot.base64_data)
        )

    def _prepare_continuation_messages(self, user_prompt, current_app, screenshot):
        """Prepare messages for continuation steps."""
        screen_info = MessageBuilder.build_screen_info(current_app)
        if user_prompt:
            text_content = f"{user_prompt}\n\n** Screen Info **\n\n{screen_info}"
        else:
            text_content = f"** Screen Info **\n\n{screen_info}"

        self._context.append(
            MessageBuilder.create_user_message(text=text_content, image_base64=screenshot.base64_data)
        )

    def _execute_llm_request(self):
        """Execute the LLM request and return thinking and action."""
        msgs = self.agent_config.lang and get_messages(self.agent_config.lang)

        if self.agent_config.verbose and msgs:
            logger.info("\n" + "=" * 50)
            logger.info(f"🤔 {msgs['thinking']}:")
            logger.info("-" * 50)

        try:
            raw_content = self._stream_request(self._context)

            if self.agent_config.verbose:
                print()

            if not raw_content:
                logger.info("No content output")

            return raw_content

        except Exception as e:
            logger.exception(e)
            raise

    def _parse_action(self, llm_output: str):
        """Parse the action from tool calls or raw content."""
        func_name = "finish"
        func_args = {"message": "未触发工具调用"}

        try:
            func_name, func_args = self.parser.parse(llm_output, 0, 0)
            action = {"action": func_name}
            action.update(func_args)
            if func_name in ["answer", "ask_user", "terminate"] or "finish" in func_name:
                action["_metadata"] = "finish"
        except ValueError as e:
            if self.agent_config.verbose:
                logger.warning(f"Failed to parse action: {e}, treating as finish")
            action = {"_metadata": "finish", "message": llm_output}

        return action, func_name, func_args

    def _log_thinking_and_action(self, thinking, func_name, func_args):
        """Log thinking content and action to console."""
        msgs = get_messages(self.agent_config.lang)

        if self.agent_config.verbose:
            logger.info("-" * 50)
            logger.info(f"⚙️ {msgs['action']}:")
            logger.info("%s %s", func_name, func_args)
            logger.info("=" * 50 + "\n")

    def _report_thinking_and_action(self, thinking, action, screenshot):
        """Report thinking and action events."""
        self._report_generator.add_event(ReportEvent(
            event_type=EventType.GLM_THINKING,
            content=thinking,
            step_number=self._step_count,
            screenshot_path=screenshot.screenshot_path
        ))
        func_name = action.get("action", "")
        action["coor_mode"] = "relative"
        event_data = {
            "action": action,
            "screen_width": screenshot.width,
            "screen_height": screenshot.height,
        }

        event_data.update(action.get("args", {}))

        self._report_generator.add_event(ReportEvent(
            event_type=EventType.GLM_ACTION,
            content=f"Action: {func_name}",
            data=event_data,
            screenshot_path=screenshot.screenshot_path,
            step_number=self._step_count
        ))

        self._context[-1] = MessageBuilder.remove_images_from_message(self._context[-1])

    def _execute_action(self, action, func_name, func_args, mcp_session):
        """Execute the parsed action."""
        if action.get("_metadata") == "finish":
            return ActionResult(success=True, should_finish=True, message=func_args.get("message"))

        try:
            result = self.device.call_tool(func_name, func_args)
            # 如果工具有输出, 则保存输出内容到上下文, 否则不保存
            if result.output:
                self._context.append({
                    "role": "tool",
                    "name": func_name,
                    "content": result.output
                })
            return ActionResult(success=result.success, should_finish=False, message=result.output)
        except Exception as e:
            logger.exception(e)
            return ActionResult(success=False, should_finish=True, message=str(e))

    def _report_step_end(self, result):
        """Report the step end event with post-action screenshot."""
        post_screenshot = self.device.get_screenshot(save_to_report=True)
        self._report_generator.add_event(ReportEvent(
            event_type=EventType.GLM_STEP_END,
            content=f"Step {self._step_count} completed",
            data={"result": result.message, "success": result.success},
            screenshot_path=post_screenshot.screenshot_path,
            step_number=self._step_count
        ))

    def _append_assistant_response(self, llm_output):
        """Append assistant's thinking and action to context."""
        self._context.append(
            MessageBuilder.create_assistant_message(
                f"```{llm_output}```"
            )
        )

    def _is_action_finished(self, action, result):
        """Check if the action is finished."""
        return action.get("_metadata") == "finish" or result.should_finish

    def _log_if_finished(self, finished, action, result):
        """Log completion message if task is finished."""
        if not finished or not self.agent_config.verbose:
            return

        msgs = get_messages(self.agent_config.lang)
        logger.info("\n" + "?? " + "=" * 48)
        logger.info(
            f"✅ {msgs['task_completed']}: {result.message or action.get('message', msgs['done'])}"
        )
        logger.info("=" * 50 + "\n")

    def _report_step_start(self):
        """Report the step start event."""
        self._report_generator.add_event(ReportEvent(
            event_type=EventType.GLM_STEP_START,
            content=f"Step {self._step_count} started",
            step_number=self._step_count
        ))

    def _execute_step(
            self, user_prompt: str | None = None, is_first: bool = False, mcp_session=None
    ) -> StepResult:
        """Execute a single step of the agent's task."""
        self._step_count += 1
        mcp_tool_str = self._get_tools_list_for_llm()

        self._report_step_start()

        screenshot, current_app = self._capture_step_state()

        if is_first:
            self._prepare_first_step_messages(user_prompt, current_app, screenshot, mcp_tool_str)
        else:
            self._prepare_continuation_messages(user_prompt, current_app, screenshot)

        llm_output = self._execute_llm_request()

        action, func_name, func_args = self._parse_action(llm_output)

        self._log_thinking_and_action(llm_output, func_name, func_args)
        self._report_thinking_and_action(llm_output, action, screenshot)

        result = self._execute_action(action, func_name, func_args, mcp_session)
        self._report_step_end(result)

        action_end_timestamp = time.time()

        self._append_assistant_response(llm_output)

        finished = self._is_action_finished(action, result)
        self._log_if_finished(finished, action, result)
        wait_if_not_exceed(self.agent_config.action_interval, action_end_timestamp)

        return StepResult(
            success=result.success,
            finished=finished,
            action=action,
            thinking=llm_output,
            message=result.message or action.get("message"),
        )

    def _stream_request(
            self,
            messages: list[dict[str, Any]],
            tools: Optional[List] = None,
    ) -> str:
        stream = self._create_completion_stream(messages, tools)
        return self._process_stream_response(stream)

    @property
    def context(self) -> list[dict[str, Any]]:
        return self._context.copy()

    @property
    def step_count(self) -> int:
        return self._step_count

    @property
    def screenshot(self) -> list[Any]:
        return self._screenshot.copy()

    @property
    def is_running(self) -> bool:
        return self._is_running

    def clean_up(self):
        self.device.clean_up()
