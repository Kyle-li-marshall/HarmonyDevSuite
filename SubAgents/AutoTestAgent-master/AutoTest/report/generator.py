"""Report generator for execution tracking."""

import base64
from datetime import datetime
import json
import os
from pathlib import Path
import re
import time

from openai.types.responses import ResponseFunctionToolCall, ResponseReasoningItem

from AutoTest.common.logger import logger
from AutoTest.common.protocols.reporter_abs import ReporterAbs
from AutoTest.common.types.reporter_types import EventType, ReportEvent, Step
from AutoTest.report.renderers import render_html, render_json, render_markdown


class ReportGenerator(ReporterAbs):
    """测试执行报告生成器，继承自 ReporterAbs 抽象基类。"""

    def __init__(self, task: str, task_name: str, output_dir: str | None = None):
        """
        Initialize report generator.

        Args:
            output_dir: Directory to save reports and screenshots. If None, uses "reports" and creates timestamped subdirectory.
        """
        if output_dir:
            self.base_output_dir = Path(output_dir)
            self.use_timestamp_dir = False
        else:
            self.base_output_dir = Path("reports")
            self.use_timestamp_dir = True

        self.base_output_dir.mkdir(parents=True, exist_ok=True)

        self.events: list[ReportEvent] = []
        self.task: str = ""
        self.start_time: datetime | None = None
        self.end_time: datetime | None = None
        self.report_dir: Path | None = None
        self.screenshot_dir: Path | None = None
        self.video_dir: Path | None = None
        self.layout_dir: Path | None = None
        self.status: str | None = None
        self.test_case: str = ""
        self.total_tokens: dict[str, int] = {"total": 0}
        self.token_io: dict[str, dict[str, int]] = {}
        # 截图路径 → DOM 布局文件路径映射（save_screenshot 落盘时记录，供 verify 取布局）
        self._layout_paths: dict[str, str] = {}
        self.set_test_case(task_name)
        self.initialize_report_dir()
        self.step_content: list[Step] = []
        self.set_task(task)

    # ==================== 实现 ReporterAbs 抽象方法 ====================

    def task_start(self, *args, **kwargs) -> None:
        """任务开始事件"""
        """Mark task start time."""
        self.start_time = datetime.now()
        self.add_event(ReportEvent(event_type=EventType.TASK_START, content=f"Task started: {self.task}"))

    def task_end(self, *args, **kwargs) -> None:
        """任务结束事件"""
        task_result = kwargs.get("task_result", "")
        self.end_task(task_result)
        # Generate and save reports
        logger.info("\nGenerating execution reports...")
        saved_files = self.save_all()
        self.print_token_summary()
        logger.info("Reports saved:")
        for format_name, filepath in saved_files.items():
            absolute_path = os.path.abspath(filepath).replace("\\", "/")
            logger.info(f"  - {format_name.upper()}: file://{absolute_path}")

    def planner_agent_start(self, *args, **kwargs) -> None:
        """决策代理启动事件"""
        agent = kwargs.get("agent")
        current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        self.add_event(
            ReportEvent(event_type=EventType.PLANNER_START, content=f"[{current_time}] Agent {agent.name} started")
        )

    def planner_agent_end(self, *args, **kwargs) -> None:
        """决策代理结束事件"""
        agent = kwargs.get("agent")
        output = kwargs.get("output")
        current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        self.add_event(
            ReportEvent(
                event_type=EventType.PLANNER_END,
                content=f"[{current_time}] Agent {agent.name} finished",
                data={"output": str(output)},
            )
        )

    def planner_llm_start(self, *args, **kwargs) -> None:
        """LLM 调用开始事件"""
        turn_count = kwargs.get("turn_count")
        screenshot = kwargs.get("screenshot")
        now = datetime.now()
        current_time = now.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        self.add_event(
            ReportEvent(
                event_type=EventType.PLANNER_OBSERVATION,
                content=f"[{current_time}] Current Screen Observation",
                screenshot_path=screenshot.screenshot_path,
                step_number=turn_count + 1,
            )
        )
        step = Step(
            index=len(self.step_content),
            step_type="planner",
            screenshot_path=screenshot.screenshot_path,
            timestamp=time.time(),
        )
        self.step_content.append(step)

    def planner_llm_end(self, *args, **kwargs) -> None:
        """LLM 调用结束事件"""
        response = kwargs.get("response")
        agent = kwargs.get("agent")
        turn_count = kwargs.get("turn_count")
        time_calculate = kwargs.get("time_calculate")
        current_time = time_calculate.end_time.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        duration = time_calculate.duration
        # 2. 解析并打印 Reasoning（思维链）
        summary_text = ""
        for item in response.output:
            if isinstance(item, ResponseReasoningItem):
                summary_text = ""
                for summary in item.summary:
                    if hasattr(summary, "text"):
                        summary_text = summary.text
                        break
                self.add_event(
                    ReportEvent(
                        event_type=EventType.PLANNER_THINKING,
                        content=f"[{current_time}] [Duration: {duration:.2f}s] {summary_text}",
                        screenshot_path=None,
                        step_number=turn_count,
                        data={"duration_seconds": duration},
                    )
                )

        summary_title = "规划Agent任务总结"
        # 3. 解析并打印工具调用
        for item in response.output:
            if isinstance(item, ResponseFunctionToolCall):
                try:
                    args = json.loads(item.arguments)
                    if item.name == "execute":
                        tool_args = json.loads(item.arguments)
                        message = tool_args.get("message", "")
                        summary_title = f"调用执行Agent执行: {message}"
                    else:
                        summary_title = f"调用{item.name}工具, args: {args}"
                    self.add_event(
                        ReportEvent(
                            event_type=EventType.PLANNER_TOOL_CALL,
                            content=f"[{current_time}] Called tool: {item.name}",
                            data={"tool_name": item.name, "arguments": args, "duration_seconds": duration},
                            screenshot_path=None,
                            step_number=turn_count,
                        )
                    )
                except json.JSONDecodeError:
                    logger.warning(f"[{agent.name}] Failed to parse tool arguments: {item.arguments}")

        if response.usage:
            self.add_token_usage(
                {
                    "input_tokens": response.usage.input_tokens,
                    "output_tokens": response.usage.output_tokens,
                    "total_tokens": response.usage.total_tokens,
                },
                source="Planner",
            )

        # 黑屏/DOM 模式下 planner 轮次不注入截图（on_llm_start 提前 return），
        # planner_llm_start 未记录 planner 步骤，此时 step_content[-1] 属于其他
        # 类型步骤，不得覆盖其标题（否则污染 verify 时间线的步骤过滤）
        if self.step_content and self.step_content[-1].step_type == "planner":
            self.step_content[-1].title = summary_title
            self.step_content[-1].desc = summary_text

    def planner_tools_start(self, *args, **kwargs) -> None:
        """工具调用开始事件"""
        tool = kwargs.get("tool")
        screenshot = kwargs.get("screenshot")
        now = datetime.now()
        current_time = now.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        # Extract tool arguments for visualization
        event_data = {"tool_name": tool.name}

        self.add_event(
            ReportEvent(
                event_type=EventType.MCP_TOOL_START,
                content=f"[{current_time}] Starting tool: {tool.name}",
                data=event_data,
                screenshot_path=screenshot.screenshot_path,
            )
        )

        step = Step(
            index=len(self.step_content),
            step_type="tool_start",
            screenshot_path=screenshot.screenshot_path,
            timestamp=time.time(),
            title=f"调用{tool.name}工具",
        )

        self.step_content.append(step)

    def planner_tools_end(self, *args, **kwargs) -> None:
        """工具调用结束事件"""
        screenshot = kwargs.get("screenshot")
        tool = kwargs.get("tool")
        result = kwargs.get("result")
        time_calculate = kwargs.get("time_calculate")
        duration = time_calculate.duration
        now = datetime.now()
        current_time = now.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        # Parse result if it's JSON to extract action data for visualization
        event_data = {"tool_name": tool.name, "result": result, "duration_seconds": duration}
        try:
            parsed_result = json.loads(result)
            if isinstance(parsed_result, dict):
                event_data.update(parsed_result)
        except json.JSONDecodeError:
            pass

        self.add_event(
            ReportEvent(
                event_type=EventType.MCP_TOOL_END,
                content=f"[{current_time}] [Duration: {duration:.2f}s] Tool {tool.name} completed",
                data=event_data,
                screenshot_path=screenshot.screenshot_path,
            )
        )
        step = Step(
            index=len(self.step_content),
            step_type="tool_end",
            screenshot_path=screenshot.screenshot_path,
            timestamp=time.time(),
            title=f"结束{tool.name}工具调用",
            desc=result,
        )

        self.step_content.append(step)

    def execute_agent_step_start(self, *args, **kwargs) -> None:
        """执行步骤开始事件"""
        step_count = kwargs.get("step_count")
        current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        self.add_event(
            ReportEvent(
                event_type=EventType.GLM_STEP_START,
                content=f"[{current_time}] Step {step_count} started",
                step_number=step_count,
            )
        )

    def execute_agent_do_start(self, *args, **kwargs) -> None:
        """执行动作开始事件"""
        time_calculate = kwargs.get("time_calculate")
        thinking = kwargs.get("thinking")
        screenshot = kwargs.get("screenshot")
        action = kwargs.get("action")
        step_count = kwargs.get("step_count")
        llm_duration_str = f"{time_calculate.duration:.2f}s"
        now = datetime.now()
        current_time = now.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]

        metadata = action.get("_metadata", "")
        if metadata == "finish":
            title = action.get("message", "")
        else:
            title = action.get("log", "")

        self.add_event(
            ReportEvent(
                event_type=EventType.GLM_THINKING,
                content=f"[{current_time}] [Duration: {llm_duration_str}] {thinking}",
                step_number=step_count,
                data={"duration_seconds": time_calculate.duration},
            )
        )

        self.add_event(
            ReportEvent(
                event_type=EventType.GLM_ACTION,
                content=f"[{current_time}] Action: {json.dumps(action, ensure_ascii=False)}",
                data={"action": action, "screen_width": screenshot.width, "screen_height": screenshot.height},
                screenshot_path=screenshot.screenshot_path,
                step_number=step_count,
            )
        )

        step = Step(
            index=len(self.step_content),
            step_type="execute_agent_start",
            screenshot_path=screenshot.screenshot_path,
            timestamp=time_calculate.start_time.timestamp(),
            title=title,
            desc=thinking,
            is_black_screen=bool(kwargs.get("is_black_screen", False)),
        )
        self.step_content.append(step)

    def execute_agent_do_end(self, *args, **kwargs) -> None:
        """执行动作结束事件"""
        time_calculate = kwargs.get("time_calculate")
        result = kwargs.get("result")
        screenshot = kwargs.get("screenshot")
        step_count = kwargs.get("step_count")
        action_duration_str = f"{time_calculate.duration:.2f}s"
        current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        self.add_event(
            ReportEvent(
                event_type=EventType.GLM_STEP_END,
                content=f"[{current_time}] [Duration: {action_duration_str}] Step {step_count} completed",
                data={"result": result.message, "success": result.success, "duration_seconds": time_calculate.duration},
                screenshot_path=screenshot.screenshot_path,
                step_number=step_count,
            )
        )

        step = Step(
            index=len(self.step_content),
            step_type="execute_agent_end",
            screenshot_path=screenshot.screenshot_path,
            timestamp=time_calculate.end_time.timestamp(),
            title="动作执行结束",
            **self._save_post_action_probes(kwargs.get("post_action_probes") or []),
        )
        self.step_content.append(step)

    def _save_post_action_probes(self, probes: list) -> dict[str, str]:
        """动作后取证证据落盘：截图+布局存入报告目录，返回 Step 的取证字段。

        probes 为 perception.post_action_probe.ProbeResult 列表（duck-typing 访问，
        避免报告层反向 import 执行层类型）。落盘失败仅告警，不影响步骤记录。
        """
        conclusions = [getattr(p, "conclusion", "") for p in probes if getattr(p, "conclusion", "")]
        fields: dict[str, str] = {"post_action_check": "；".join(conclusions)}
        for probe in reversed(probes):
            base64_data = getattr(probe, "screenshot_base64", "") or ""
            if not base64_data:
                continue
            try:
                # 最后一份取证快照最接近步骤末状态；布局文件经 save_screenshot 注册到 _layout_paths
                fields["post_action_screenshot_path"] = self.save_screenshot(
                    base64_data, getattr(probe, "layout_data", "") or "", prefix="post_action"
                )
                break
            except Exception as e:
                logger.warning(f"[ReportGenerator] 动作后取证证据落盘失败: {e}")
                break
        return fields

    def execute_agent_step_end(self, *args, **kwargs) -> None:
        """执行步骤结束事件"""
        pass

    def token_usage(self, *args, **kwargs) -> None:
        """token 统计事件"""
        usage = kwargs.get("usage", {})
        source = kwargs.get("source", "Unknown")
        self.add_token_usage(usage, source)

    def verify_start(self, *args, **kwargs) -> None:
        pass

    def verify_end(self, *args, **kwargs) -> None:
        pass

    # ==================== 原有方法 ====================

    def add_token_usage(self, usage: dict, source: str = "Unknown") -> None:
        """Accumulate token usage."""
        if usage and "total_tokens" in usage:
            total = usage["total_tokens"]
            self.total_tokens["total"] += total

            if source not in self.total_tokens:
                self.total_tokens[source] = 0
            self.total_tokens[source] += total

            io = self.token_io.setdefault(source, {"input": 0, "output": 0, "total": 0})
            io["input"] += usage.get("input_tokens", 0)
            io["output"] += usage.get("output_tokens", 0)
            io["total"] += total

    def token_summary_buckets(self) -> dict[str, dict[str, int]]:
        """将各 source 归并到 planner / execute / verify / other 桶，返回 input/output/total 汇总。"""
        bucket_map = {
            "Planner": "Planner",
            "Executor(General)": "Execute",
            "Executor(GLM)": "Execute",
            "Executor(MCP)": "Execute",
            "HypiumMCPAgent": "Execute",
            "Verify": "Verify",
            # 最终结果评判属于验证链路，明细保留 Judge source，汇总归入 Verify
            "Judge": "Verify",
        }
        buckets: dict[str, dict[str, int]] = {}
        for source, io in self.token_io.items():
            bucket = bucket_map.get(source, "Other")
            target = buckets.setdefault(bucket, {"input": 0, "output": 0, "total": 0})
            target["input"] += io["input"]
            target["output"] += io["output"]
            target["total"] += io["total"]
        return buckets

    def print_token_summary(self) -> None:
        """在控制台汇总打印 planner / execute / verify 三 Agent 的 token 消耗。"""
        if not self.total_tokens:
            return

        buckets = self.token_summary_buckets()
        lines = ["===== Token 消耗汇总 ====="]
        for name in ("Planner", "Execute", "Verify", "Other"):
            if name not in buckets:
                continue
            io = buckets[name]
            lines.append(f"  {name} Token Usage: Input={io['input']}, Output={io['output']}. Total={io['total']}")
        lines.append(
            f"  总计 Token Usage: Input={self._total_io('input')}, Output={self._total_io('output')}. "
            f"Total={self.total_tokens.get('total', 0)}"
        )
        logger.info("\n".join(lines))

    def _total_io(self, key: str) -> int:
        """汇总所有 source 的 input/output 统计。"""
        return sum(io.get(key, 0) for io in self.token_io.values())

    def add_event(self, event: ReportEvent) -> None:
        """Add an event to the timeline."""
        self.events.append(event)

    def set_task(self, task: str) -> None:
        """Set the task."""
        self.task = task
        self.step_content.append(Step(index=0, step_type="task", title=task, desc=task, timestamp=time.time()))

    def set_test_case(self, test_case: str) -> None:
        """Set the test case name."""
        self.test_case = test_case

    def end_task(self, result: str) -> None:
        """Mark task end time."""
        self.end_time = datetime.now()

        # Determine status based on result content
        if result.startswith("Error:"):
            self.status = "FAIL"
        else:
            # Regex for Chinese task result
            match = re.search(r"结果\s*[:：]\s*(不?通过)", result)
            if match:
                self.status = "PASS" if match.group(1) == "通过" else "FAIL"
            else:
                self.status = "UNKNOWN"

        self.add_event(ReportEvent(event_type=EventType.TASK_END, content=f"Task completed: {result}"))

    def save_screenshot(self, base64_data: str, layout_data: str = "", prefix: str = "screenshot") -> str:
        """
        Save screenshot to report directory.

        Args:
            base64_data: Base64 encoded image data
            layout_data: str layout
            prefix: Prefix for filename

        Returns:
            Path to saved screenshot
        """
        if self.screenshot_dir is None:
            raise RuntimeError("Screenshot directory not initialized. Call save_all() first or set report directory.")

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        filename = f"{prefix}_{timestamp}.jpeg"
        filepath = self.screenshot_dir / filename

        image_data = base64.b64decode(base64_data)
        with open(filepath, "wb") as f:
            f.write(image_data)

        layout_filepath = self.layout_dir / f"{prefix}_{timestamp}.json"
        with open(layout_filepath, "w", encoding="utf-8") as f:
            f.write(layout_data)

        self._layout_paths[str(filepath)] = str(layout_filepath)
        return str(filepath)

    def get_layout_path(self, screenshot_path: str) -> str:
        """截图路径 → 对应 DOM 布局文件路径；未记录返回空字符串。"""
        return self._layout_paths.get(screenshot_path, "")

    def generate_html(self) -> str:
        """Generate HTML report."""
        return render_html(self)

    def generate_markdown(self) -> str:
        """Generate Markdown report."""
        return render_markdown(self)

    def generate_json(self) -> str:
        """Generate JSON report."""
        return render_json(self)

    def initialize_report_dir(self, base_filename: str | None = None) -> None:
        """
        Initialize report directory structure.

        Args:
            base_filename: Base filename (without extension). If None, uses timestamp.
        """
        if base_filename is None:
            base_filename = datetime.now().strftime("%Y-%m-%d-%H-%M-%S")

        # Create report directory
        if self.use_timestamp_dir:
            self.report_dir = self.base_output_dir / base_filename
        else:
            self.report_dir = self.base_output_dir

        if not self.test_case:
            self.test_case = os.path.basename(self.report_dir)

        self.report_dir.mkdir(parents=True, exist_ok=True)

        # Create screenPath subdirectory for screenshots
        self.screenshot_dir = self.report_dir / "screenPath"
        self.screenshot_dir.mkdir(exist_ok=True)

        # Create layout subdirectory for layout
        self.layout_dir = self.report_dir / "layout"
        self.layout_dir.mkdir(exist_ok=True)

        # video path
        self.video_dir = self.report_dir / "videoPath"
        self.video_dir.mkdir(exist_ok=True)

    def save_all(self, base_filename: str | None = None) -> dict[str, str]:
        """
        Save all report formats.

        Args:
            base_filename: Base filename (without extension). If None, uses timestamp.

        Returns:
            Dictionary mapping format to filepath
        """
        if base_filename is None:
            base_filename = datetime.now().strftime("%Y-%m-%d-%H-%M-%S")

        # Initialize report directory if not already done
        if self.report_dir is None or self.screenshot_dir is None:
            self.initialize_report_dir(base_filename)

        saved_files = {}

        html_path = self.report_dir / f"{base_filename}.html"
        with open(html_path, "w", encoding="utf-8") as f:
            f.write(self.generate_html())
        saved_files["html"] = str(html_path)

        md_path = self.report_dir / f"{base_filename}.md"
        with open(md_path, "w", encoding="utf-8") as f:
            f.write(self.generate_markdown())
        saved_files["markdown"] = str(md_path)

        json_path = self.report_dir / f"{base_filename}.json"
        with open(json_path, "w", encoding="utf-8") as f:
            f.write(self.generate_json())
        saved_files["json"] = str(json_path)

        return saved_files
