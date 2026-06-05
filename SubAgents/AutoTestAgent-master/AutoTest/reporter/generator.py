"""Report generator for execution tracking."""

import os
import json
import base64
import re
import logging
from datetime import datetime
from typing import List, Optional
from pathlib import Path

from .reporter_types import ReportEvent, EventType
from .html_template import generate_html_from_json
from AutoTest.models import TokenUsage
from AutoTest.utils.path_utils import get_report_base_dir
from AutoTest.logger import configure_logger

logger = logging.getLogger(__name__)


class ReportGenerator:
    """Generates execution reports with timeline and screenshots."""

    def __init__(self, output_dir: Optional[str] = None):
        """
        Initialize report generator.

        Args:
            output_dir: Base directory to save reports. If None, uses project_root/reports/single_task.
                       Reports will be organized by date: output_dir/YYYY-MM-DD/HH-MM-SS.html
        """
        if output_dir:
            self.base_output_dir = Path(output_dir)
        else:
            self.base_output_dir = get_report_base_dir() / "single_task"
        self.base_output_dir.mkdir(parents=True, exist_ok=True)

        self.events: List[ReportEvent] = []
        self.task: str = ""
        self.start_time: Optional[datetime] = None
        self.end_time: Optional[datetime] = None
        self.report_dir: Optional[Path] = None
        self.screenshot_dir: Optional[Path] = None
        self.layout_dir: Optional[Path] = None
        self.status: Optional[str] = None
        self.test_case: str = ""
        self.total_tokens: dict = {
            "total": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "reasoning_tokens": 0,
            "cached_tokens": 0,
            "sources": {}
        }
        self.step_tokens: list[dict] = []
        self._base_filename: str = ""

    def add_token_usage(self, usage: dict, source: str = "Unknown", step_number: int = None) -> None:
        """Accumulate token usage from dict, converting to TokenUsage internally."""
        if not usage or "total_tokens" not in usage:
            return

        token = TokenUsage(
            input_tokens=usage.get("input_tokens", 0),
            output_tokens=usage.get("output_tokens", 0),
            total_tokens=usage.get("total_tokens", 0),
            reasoning_tokens=usage.get("reasoning_tokens", 0),
            cached_tokens=usage.get("cached_tokens", 0),
        )

        self.total_tokens["total"] += token.total_tokens
        self.total_tokens["input_tokens"] += token.input_tokens
        self.total_tokens["output_tokens"] += token.output_tokens
        self.total_tokens["reasoning_tokens"] += token.reasoning_tokens
        self.total_tokens["cached_tokens"] += token.cached_tokens

        if source not in self.total_tokens["sources"]:
            self.total_tokens["sources"][source] = {
                "total": 0, "input_tokens": 0, "output_tokens": 0,
                "reasoning_tokens": 0, "cached_tokens": 0
            }
        src = self.total_tokens["sources"][source]
        src["total"] += token.total_tokens
        src["input_tokens"] += token.input_tokens
        src["output_tokens"] += token.output_tokens
        src["reasoning_tokens"] += token.reasoning_tokens
        src["cached_tokens"] += token.cached_tokens

        step_record = {
            "step": step_number if step_number is not None else len(self.step_tokens) + 1,
            "source": source,
            "timestamp": datetime.now().isoformat(),
            **token.to_dict(),
        }
        self.step_tokens.append(step_record)

    def add_event(self, event: ReportEvent) -> None:
        """Add an event to the timeline."""
        self.events.append(event)
        self._flush_json()

    def _flush_json(self) -> None:
        """增量写入 JSON 文件，供前端实时读取"""
        if self.report_dir is None:
            return
        try:
            base_filename = getattr(self, '_base_filename', datetime.now().strftime("%H-%M-%S"))
            json_path = self.report_dir / f"{base_filename}.json"
            with open(json_path, "w", encoding="utf-8") as f:
                f.write(self.generate_json())
        except Exception:
            pass

    def set_task(self, task: str) -> None:
        """Set the task."""
        self.task = task

    def set_test_case(self, test_case: str) -> None:
        """Set the test case name."""
        self.test_case = test_case

    def start_task(self) -> None:
        """Mark task start time."""
        self.start_time = datetime.now()
        self.add_event(ReportEvent(
            event_type=EventType.TASK_START,
            content=f"Task started: {self.task}"
        ))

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

        self.add_event(ReportEvent(
            event_type=EventType.TASK_END,
            content=f"Task completed: {result}"
        ))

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
        with open(layout_filepath, "w") as f:
            json.dump(layout_data, f)

        return str(filepath)

    def _format_token_detail(self) -> str:
        """格式化 Token 明细（用于 Markdown 报告）"""
        sources = self.total_tokens.get("sources", {})
        parts = [f"输入: {self.total_tokens.get('input_tokens', 0)}",
                 f"输出: {self.total_tokens.get('output_tokens', 0)}"]
        if self.total_tokens.get("reasoning_tokens", 0) > 0:
            parts.append(f"推理: {self.total_tokens['reasoning_tokens']}")
        if self.total_tokens.get("cached_tokens", 0) > 0:
            parts.append(f"缓存: {self.total_tokens['cached_tokens']}")
        detail = " | ".join(parts)
        if sources:
            src_parts = [f"{k}: {v.get('total', 0)}" for k, v in sources.items()]
            detail += f" | 来源: {', '.join(src_parts)}"
        return detail

    def generate_markdown(self) -> str:
        """Generate Markdown report."""
        token_detail = self._format_token_detail()
        md_content = f"""# 执行报告

## 任务信息
- **测试用例**: {self.test_case}
- **任务名称**: {self.task}
- **开始时间**: {self.start_time.isoformat() if self.start_time else 'N/A'}
- **结束时间**: {self.end_time.isoformat() if self.end_time else 'N/A'}
- **Token消耗**: {self.total_tokens.get('total', 0)} ({token_detail})
- **总事件数**: {len(self.events)}

## 执行时间线

"""

        for event in self.events:
            event_type_emoji = {
                EventType.TASK_START: "🚀",
                EventType.TASK_END: "✅",
                EventType.PLANNER_START: "🧠",
                EventType.PLANNER_OBSERVATION: "👀",
                EventType.PLANNER_THINKING: "💭",
                EventType.PLANNER_TOOL_CALL: "🔧",
                EventType.PLANNER_END: "🏁",
                EventType.MCP_TOOL_START: "⚙️",
                EventType.MCP_TOOL_END: "✨",
                EventType.GLM_STEP_START: "📱",
                EventType.GLM_THINKING: "🤔",
                EventType.GLM_ACTION: "👆",
                EventType.GLM_STEP_END: "🎯",
                EventType.SCREENSHOT: "📸",
            }.get(event.event_type, "📌")

            md_content += f"""
### {event_type_emoji} {event.event_type.value}
**时间**: {event.timestamp.strftime('%H:%M:%S.%f')[:-3]}
{f'**步骤**: {event.step_number}' if event.step_number else ''}

{event.content}
"""

            if event.data:
                md_content += f"""
```json
{json.dumps(event.data, ensure_ascii=False, indent=2)}
```
"""

            if event.screenshot_path:
                filename = os.path.basename(event.screenshot_path)
                md_content += f"""
<img src="screenPath/{filename}" width="300" />
"""

            md_content += "\n---\n"

        return md_content

    def generate_json(self) -> str:
        """Generate JSON report."""
        report_data = {
            "test_case": self.test_case,
            "task": self.task,
            "start_time": self.start_time.isoformat() if self.start_time else None,
            "end_time": self.end_time.isoformat() if self.end_time else None,
            "total_tokens": self.total_tokens,
            "step_tokens": self.step_tokens,
            "events": [event.to_dict() for event in self.events],
        }
        return json.dumps(report_data, ensure_ascii=False, indent=2)

    def initialize_report_dir(self, base_filename: Optional[str] = None) -> None:
        """
        Initialize report directory structure.
        Reports are organized by date and task: reports/YYYY-MM-DD/HH-MM-SS/

        Args:
            base_filename: Base filename (without extension). If None, uses timestamp.
        """
        now = datetime.now()
        date_dir = now.strftime("%Y-%m-%d")
        time_dir = now.strftime("%H-%M-%S") if base_filename is None else base_filename

        # Create report directory: reports/YYYY-MM-DD/HH-MM-SS/
        self.report_dir = self.base_output_dir / date_dir / time_dir

        os.environ["HYPIUM_MCP_OUTPUT_DIR"] = str(self.report_dir)

        if not self.test_case:
            self.test_case = time_dir

        self.report_dir.mkdir(parents=True, exist_ok=True)

        # Configure logger to output to report directory
        log_file = self.report_dir / "agent.log"
        configure_logger(log_file=str(log_file))

        logger.info(f"报告目录已创建: {self.report_dir}")

        # Store the base filename for later use in save_all
        self._base_filename = time_dir

        # Create screenPath subdirectory for screenshots
        self.screenshot_dir = self.report_dir / "screenPath"
        self.screenshot_dir.mkdir(exist_ok=True)

        # Create layout subdirectory for layout
        self.layout_dir = self.report_dir / "layout"
        self.layout_dir.mkdir(exist_ok=True)

    def save_all(self, base_filename: Optional[str] = None) -> dict[str, str]:
        """
        Save all report formats.

        Args:
            base_filename: Base filename (without extension). If None, uses timestamp set in initialize_report_dir.

        Returns:
            Dictionary mapping format to filepath
        """
        if base_filename is None:
            base_filename = getattr(self, '_base_filename', datetime.now().strftime("%H-%M-%S"))

        # Initialize report directory if not already done
        if self.report_dir is None or self.screenshot_dir is None:
            self.initialize_report_dir(base_filename)

        saved_files = {}

        # Generate JSON first
        json_content = self.generate_json()

        # Generate HTML report
        html_path = self.report_dir / f"{base_filename}.html"
        with open(html_path, "w", encoding="utf-8") as f:
            f.write(generate_html_from_json(json_content))
        saved_files["html"] = str(html_path)

        md_path = self.report_dir / f"{base_filename}.md"
        with open(md_path, "w", encoding="utf-8") as f:
            f.write(self.generate_markdown())
        saved_files["markdown"] = str(md_path)

        json_path = self.report_dir / f"{base_filename}.json"
        with open(json_path, "w", encoding="utf-8") as f:
            f.write(json_content)
        saved_files["json"] = str(json_path)

        logger.info(f"报告文件已保存:")
        logger.info(f"  - HTML: {html_path}")
        logger.info(f"  - Markdown: {md_path}")
        logger.info(f"  - JSON: {json_path}")

        return saved_files

    def get_report_dir(self):
        return self.report_dir