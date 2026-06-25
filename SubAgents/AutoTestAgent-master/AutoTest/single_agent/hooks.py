import json
import os
import re
import time
from typing import Any, Optional

from agents import Agent, AgentHookContext, RunContextWrapper, RunHooks, Tool, ModelResponse
from openai.types.responses import ResponseReasoningItem, ResponseFunctionToolCall

from AutoTest.logger import logger
from AutoTest.reporter import ReportEvent, EventType
from AutoTest.single_agent.mcp import MCPDeviceAdapter
from AutoTest.utils.utils import normalize_coord
from AutoTest.apirec.context import set_step_number
from .common_errors import COMMON_ERRORS_PROMPT


def parse_thinking_content(text: str) -> str:
    """提取思考内容"""
    thinking_match = re.search(r'<thinking>(.*?)</thinking>', text, re.DOTALL)
    if thinking_match:
        return thinking_match.group(1).strip()
    return ""


def parse_judgment_content(text: str) -> str:
    """提取判定过程内容"""
    judgment_match = re.search(r'<judgment>(.*?)</judgment>', text, re.DOTALL)
    if judgment_match:
        return judgment_match.group(1).strip()
    md_match = re.search(r'##\s*判定过程\s*\n(.*?)(?=\n##\s|\Z)', text, re.DOTALL)
    if md_match:
        return md_match.group(1).strip()
    return ""


class SingleAgentHooks(RunHooks):
    """单层Agent的Hooks"""

    def __init__(
        self,
        adapter: MCPDeviceAdapter,
        report_generator=None,
        allow_image_input: bool = False,
    ):
        self.adapter = adapter
        self.report_generator = report_generator
        self.allow_image_input = allow_image_input
        self._tool_count = 0
        self._history_actions = []
        self._step_start_time: float = 0
        self._step_token_info: dict | None = None

    @staticmethod
    def _strip_verdict(text: str) -> str:
        lines = text.split('\n')
        filtered = [l for l in lines if not re.match(r'^\s*任务结果\s*[:：]', l)]
        return '\n'.join(filtered).strip()

    async def on_agent_start(self, context: AgentHookContext, agent: Agent) -> None:
        logger.info(f"[{agent.name}] Agent started")
        if self.report_generator:
            self.report_generator.add_event(ReportEvent(
                event_type=EventType.PLANNER_START,
                content=f"Agent {agent.name} started"
            ))
    async def on_agent_end(self, context: AgentHookContext, agent: Agent, output: Any) -> None:
        logger.info(f"[{agent.name}] Agent finished: {output}")
        if self.report_generator:
            self.report_generator.add_event(ReportEvent(
                event_type=EventType.PLANNER_END,
                content=f"Agent finished",
                data={"output": str(output)}
            ))

    async def on_llm_start(
        self,
        context: RunContextWrapper,
        agent: Agent,
        system_prompt: str | None,
        input_items: list,
    ) -> None:
        # 设置当前步骤号（必须在 await 之前，确保 contextvar 在当前 task 中生效）
        step_num = self._tool_count + 1
        set_step_number(step_num)
        logger.info(f"[{agent.name}] on_llm_start: set step_number={step_num}")
        
        self._step_start_time = time.time()
        self._step_token_info = None
        logger.info(f"[{agent.name}] Preparing LLM input with screenshot...")

        try:
            # 获取截图数据（adapter内部处理临时文件）
            screenshot = await self.adapter.get_screenshot()
            
            if screenshot and screenshot.base64_data:
                if self.report_generator:
                    # 使用 ReportGenerator 保存（统一的命名和时间戳）
                    screenshot_path = self.report_generator.save_screenshot(
                        screenshot.base64_data,
                        layout_data=screenshot.layout_data,
                        prefix=f"step_{self._tool_count + 1}"
                    )
                    
                    self.report_generator.add_event(ReportEvent(
                        event_type=EventType.PLANNER_OBSERVATION,
                        content="Current Screen Observation",
                        screenshot_path=screenshot_path,
                        step_number=self._tool_count + 1
                    ))

                if self.allow_image_input:
                    image_url = f"data:image/jpeg;base64,{screenshot.base64_data}"
                    image_message = {
                        "role": "user",
                        "content": [
                            {"type": "input_text", "text": "当前屏幕截图如下，请结合任务目标观察界面。"},
                            {"type": "input_image", "image_url": image_url},
                        ]
                    }
                else:
                    layout_text = screenshot.layout_data or "未获取到可访问性布局信息。"
                    if len(layout_text) > 12000:
                        layout_text = layout_text[:12000] + "\n...[layout truncated]"
                    image_message = {
                        "role": "user",
                        "content": (
                            "当前运行配置未启用图片输入，已改用可访问性布局文本作为屏幕观察。\n"
                            f"【当前屏幕布局】\n{layout_text}"
                        )
                    }
                input_items.append(image_message)
                logger.info(f"[{agent.name}] Injected screenshot")

                if self._tool_count > 0:
                    history_text = "\n".join(self._history_actions[-10:]) if self._history_actions else "无"
                    progress_hint = {
                        "role": "user",
                        "content": (
                            f"务必详细观察并描述界面内容以及相比上一步的变化，严格根据任务拆解与历史执行记录进行后续决策。\n"
                            f"【执行进度】当前已执行{self._tool_count}次操作。\n"
                            f"【操作历史】\n{history_text}"
                            f"{COMMON_ERRORS_PROMPT}"
                        )
                    }
                    input_items.append(progress_hint)

        except Exception as e:
            logger.warning(f"Failed to inject screenshot: {e}")
        


    async def on_llm_end(
        self,
        context: RunContextWrapper,
        agent: Agent,
        response: ModelResponse,
    ) -> None:
        logger.info(f"[{agent.name}] --- LLM Response ---")

        if response.output and isinstance(response.output, str):
            judgment_text = parse_judgment_content(response.output)
            
            if judgment_text:
                logger.info(f"[{agent.name}] Judgment: {judgment_text}")
                if self.report_generator:
                    self.report_generator.add_event(ReportEvent(
                        event_type=EventType.PLANNER_END,
                        content=judgment_text,
                        step_number=self._tool_count + 1
                    ))
            else:
                thinking_text = parse_thinking_content(response.output)
                
                if thinking_text:
                    logger.info(f"[{agent.name}] Thinking: {thinking_text}")
                    if self.report_generator:
                        self.report_generator.add_event(ReportEvent(
                            event_type=EventType.PLANNER_THINKING,
                            content=self._strip_verdict(thinking_text),
                            step_number=self._tool_count + 1
                        ))
                else:
                    logger.info(f"[{agent.name}] Text: {response.output}")
                    if self.report_generator:
                        self.report_generator.add_event(ReportEvent(
                            event_type=EventType.PLANNER_THINKING,
                            content=self._strip_verdict(response.output),
                            step_number=self._tool_count + 1
                        ))

        for item in response.output:
            if isinstance(item, ResponseReasoningItem):
                for summary in item.summary:
                    if hasattr(summary, 'text'):
                        text = summary.text
                        judgment_text = parse_judgment_content(text)
                        
                        if judgment_text:
                            logger.info(f"[{agent.name}] Judgment: {judgment_text}")
                            if self.report_generator:
                                self.report_generator.add_event(ReportEvent(
                                    event_type=EventType.PLANNER_END,
                                    content=judgment_text,
                                    step_number=self._tool_count + 1
                                ))
                        else:
                            thinking_text = parse_thinking_content(text)
                            
                            if thinking_text:
                                logger.info(f"[{agent.name}] Thinking: {thinking_text}")
                                if self.report_generator:
                                    self.report_generator.add_event(ReportEvent(
                                        event_type=EventType.PLANNER_THINKING,
                                        content=self._strip_verdict(thinking_text),
                                        step_number=self._tool_count + 1
                                    ))
                            else:
                                logger.info(f"[{agent.name}] Reasoning: {text}")
                                if self.report_generator:
                                    self.report_generator.add_event(ReportEvent(
                                        event_type=EventType.PLANNER_THINKING,
                                        content=self._strip_verdict(text),
                                        step_number=self._tool_count + 1
                                    ))

            if isinstance(item, ResponseFunctionToolCall):
                try:
                    args = json.loads(item.arguments)
                    logger.info(f"[{agent.name}] Tool: {item.name} args: {args}")
                    if self.report_generator:
                        self.report_generator.add_event(ReportEvent(
                            event_type=EventType.PLANNER_TOOL_CALL,
                            content=f"Called: {item.name}",
                            data={"tool_name": item.name, "arguments": args},
                            step_number=self._tool_count + 1
                        ))
                except json.JSONDecodeError:
                    logger.warning(f"Failed to parse tool args: {item.arguments}")
            if hasattr(item, 'content') and isinstance(getattr(item, 'content', None), list):
                for content in item.content:
                    if hasattr(content, 'text'):
                        text = content.text
                        logger.info(f"[{agent.name}] content: {text}")

                        if self.report_generator:
                            self.report_generator.add_event(ReportEvent(
                                event_type=EventType.PLANNER_THINKING,
                                content=self._strip_verdict(text),
                                step_number=self._tool_count + 1
                            ))

        if response.usage:
            reasoning_tokens = 0
            cached_tokens = 0
            if response.usage.output_tokens_details:
                reasoning_tokens = response.usage.output_tokens_details.reasoning_tokens or 0
            if response.usage.input_tokens_details:
                cached_tokens = response.usage.input_tokens_details.cached_tokens or 0
            logger.info(
                f"[{agent.name}] Tokens: total={response.usage.total_tokens} "
                f"input={response.usage.input_tokens} output={response.usage.output_tokens} "
                f"cached={cached_tokens}"
            )
            self._step_token_info = {
                "total_tokens": response.usage.total_tokens,
                "input_tokens": response.usage.input_tokens,
                "output_tokens": response.usage.output_tokens,
                "reasoning_tokens": reasoning_tokens,
                "cached_tokens": cached_tokens,
            }
            if self.report_generator:
                self.report_generator.add_token_usage({
                    "input_tokens": response.usage.input_tokens,
                    "output_tokens": response.usage.output_tokens,
                    "total_tokens": response.usage.total_tokens,
                    "reasoning_tokens": reasoning_tokens,
                    "cached_tokens": cached_tokens,
                }, source="SingleAgent", step_number=self._tool_count + 1)

    async def on_tool_start(
        self,
        context: RunContextWrapper,
        agent: Agent,
        tool: Tool,
    ) -> None:
        logger.info(f"[{agent.name}] Calling tool: {tool.name}")
        
        if self.report_generator:
            try:
                screenshot = await self.adapter.get_screenshot()
                
                screenshot_path = self.report_generator.save_screenshot(
                    screenshot.base64_data,
                    layout_data=screenshot.layout_data,
                    prefix=f"step_{self._tool_count + 1}"
                )
                
                event_data = {"tool_name": tool.name}
                
                if hasattr(context, 'tool_call') and context.tool_call:
                    try:
                        args = json.loads(context.tool_call.arguments)
                        event_data["arguments"] = args
                        if "log" in args:
                            self._history_actions.append(f"{len(self._history_actions) + 1}. " + args["log"])
                        
                        if tool.name in ["click", "double_click", "long_press", "long_click"]:
                            event_data["action"] = tool.name
                            if "x" in args and "y" in args:
                                event_data["point"] = [normalize_coord(args["x"]), normalize_coord(args["y"])]
                            elif "pos" in args and isinstance(args["pos"], list) and len(args["pos"]) == 2:
                                event_data["point"] = [normalize_coord(args["pos"][0]), normalize_coord(args["pos"][1])]
                        elif tool.name == "swipe":
                            if "start" in args and "end" in args:
                                start = args["start"]
                                end = args["end"]
                                if isinstance(start, list) and len(start) == 2 and isinstance(end, list) and len(end) == 2:
                                    event_data["action"] = "swipe"
                                    event_data["start"] = [normalize_coord(start[0]), normalize_coord(start[1])]
                                    event_data["end"] = [normalize_coord(end[0]), normalize_coord(end[1])]
                            elif all(k in args for k in ["start_x", "start_y", "end_x", "end_y"]):
                                event_data["action"] = "swipe"
                                event_data["start"] = [normalize_coord(args["start_x"]), normalize_coord(args["start_y"])]
                                event_data["end"] = [normalize_coord(args["end_x"]), normalize_coord(args["end_y"])]
                    except json.JSONDecodeError:
                        pass
                
                self.report_generator.add_event(ReportEvent(
                    event_type=EventType.MCP_TOOL_START,
                    content=f"Starting: {tool.name}",
                    data=event_data,
                    screenshot_path=screenshot_path,
                    step_number=self._tool_count + 1
                ))
            except Exception as e:
                logger.warning(f"Failed to capture screenshot: {e}")

    @staticmethod
    def _format_token_badge(token_info: dict) -> str:
        from AutoTest.utils.utils import format_token_display
        total = token_info.get("total_tokens", 0)
        return format_token_display(total)

    async def on_tool_end(
        self,
        context: RunContextWrapper,
        agent: Agent,
        tool: Tool,
        result: str,
    ) -> None:
        result_str = str(result)[:200]
        elapsed = time.time() - self._step_start_time if self._step_start_time else 0
        elapsed_str = f"{elapsed:.1f}s" if elapsed < 60 else f"{elapsed / 60:.1f}m"
        token_str = f"Token: {self._format_token_badge(self._step_token_info)}" if self._step_token_info else ""
        step_meta = f"[Step {self._tool_count + 1} | {elapsed_str}"
        if token_str:
            step_meta += f" | {token_str}"
        step_meta += "]"
        logger.info(f"[{agent.name}] {step_meta} Tool {tool.name} result: {result_str}")
        self._tool_count += 1
        
        if self.report_generator:
            try:
                # 获取截图数据
                screenshot = await self.adapter.get_screenshot()
                
                # 使用 ReportGenerator 保存
                screenshot_path = self.report_generator.save_screenshot(
                    screenshot.base64_data,
                    layout_data=screenshot.layout_data,
                    prefix=f"step_{self._tool_count}"
                )
                
                event_data = {"tool_name": tool.name, "result": result_str}
                
                # result可能是dict/list/string，需要先转string再尝试解析
                if isinstance(result, (dict, list)):
                    event_data["raw_result"] = result
                else:
                    try:
                        parsed = json.loads(str(result))
                        if isinstance(parsed, dict):
                            event_data.update(parsed)
                    except json.JSONDecodeError:
                        pass
                
                self.report_generator.add_event(ReportEvent(
                    event_type=EventType.MCP_TOOL_END,
                    content=f"Completed: {tool.name}",
                    data=event_data,
                    screenshot_path=screenshot_path,
                    step_number=self._tool_count
                ))
            except Exception as e:
                logger.warning(f"Failed to capture screenshot: {e}")

        if tool.name == "start_app" and "failed!" in result:
            raise RuntimeError(f"任务终止: {result}")
