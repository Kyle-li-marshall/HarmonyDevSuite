"""报告渲染器：HTML/Markdown/JSON 生成。

从 ReportGenerator 提取的渲染逻辑，接收 generator 访问其只读字段。
"""

from __future__ import annotations

import json
import math
import os
from typing import TYPE_CHECKING

from AutoTest.common.types.reporter_types import EventType

if TYPE_CHECKING:
    from AutoTest.report.generator import ReportGenerator


def render_html(gen: ReportGenerator) -> str:
    """生成 HTML 报告。"""
    [event.to_dict() for event in gen.events]

    token_breakdown_html = ""
    if gen.total_tokens:
        rows = ""
        for name in ("Planner", "Execute", "Verify", "Other"):
            io = gen.token_summary_buckets().get(name)
            if io:
                rows += f"<tr><td>{name}</td><td>{io['input']}</td><td>{io['output']}</td><td>{io['total']}</td></tr>"
        token_breakdown_html = f"""
        <table class="token-table">
            <thead><tr><th>Agent</th><th>Input</th><th>Output</th><th>Total</th></tr></thead>
            <tbody>{rows}</tbody>
        </table>"""

    status_badge = ""
    if gen.status == "PASS":
        status_badge = '<span class="status-badge status-pass">PASS</span>'
    elif gen.status == "FAIL":
        status_badge = '<span class="status-badge status-fail">FAIL</span>'
    elif gen.status == "UNKNOWN":
        status_badge = '<span class="status-badge status-unknown">UNKNOWN</span>'

    html_content = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="device-width, initial-scale=1.0">
    <title>执行报告 - {gen.task}</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            margin: 0;
            padding: 20px;
            background-color: #f5f5f5;
        }}
        .container {{
            max-width: 1200px;
            margin: 0 auto;
            background-color: white;
            padding: 30px;
            border-radius: 8px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        }}
        h1 {{
            color: #333;
            border-bottom: 2px solid #4CAF50;
            padding-bottom: 10px;
        }}
        .meta {{
            background-color: #f9f9f9;
            padding: 15px;
            border-radius: 5px;
            margin-bottom: 20px;
        }}
        .meta-item {{
            margin: 5px 0;
            color: #666;
        }}
        .token-table {{
            border-collapse: collapse; margin-top: 8px; font-size: 13px;
        }}
        .token-table th, .token-table td {{
            border: 1px solid #ddd; padding: 4px 12px; text-align: left;
        }}
        .token-table th {{
            background-color: #f5f5f5; font-weight: 600;
        }}
        .timeline {{
            margin-top: 30px;
        }}
        .event {{
            margin-bottom: 20px;
            padding: 15px;
            border-left: 4px solid #ddd;
            background-color: #fafafa;
            border-radius: 0 5px 5px 0;
        }}
        .event.task {{ border-left-color: #607D8B; background-color: #ECEFF1; }}
        .event.planner {{ border-left-color: #2196F3; background-color: #E3F2FD; }}
        .event.mcp {{ border-left-color: #FF9800; background-color: #FFF3E0; }}
        .event.glm {{ border-left-color: #4CAF50; background-color: #E8F5E9; }}
        .event.screenshot {{ border-left-color: #9C27B0; background-color: #F3E5F5; }}
        .event-header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 10px;
        }}
        .event-type {{
            font-weight: bold;
            text-transform: uppercase;
            font-size: 12px;
            padding: 3px 8px;
            border-radius: 3px;
            color: white;
        }}
        .event-type.planner {{ background-color: #2196F3; }}
        .event-type.mcp {{ background-color: #FF9800; }}
        .event-type.glm {{ background-color: #4CAF50; }}
        .event-type.screenshot {{ background-color: #9C27B0; }}
        .event-type.task {{ background-color: #607D8B; }}
        .event-time {{ color: #999; font-size: 12px; }}
        .event-content {{ margin: 10px 0; white-space: pre-wrap; word-wrap: break-word; }}
        .event-data {{
            background-color: rgba(0,0,0,0.05);
            padding: 10px;
            border-radius: 5px;
            font-family: 'Courier New', monospace;
            font-size: 12px;
            overflow-x: auto;
        }}
        .screenshot-container {{
            margin: 15px auto;
            border: 1px solid #ddd;
            border-radius: 8px;
            overflow: hidden;
            background-color: white;
            display: block;
            position: relative;
            width: fit-content;
            max-width: 100%;
        }}
        .screenshot-label {{
            background-color: #f0f0f0;
            padding: 8px 12px;
            font-size: 13px;
            font-weight: 500;
            color: #555;
            border-bottom: 1px solid #ddd;
        }}
        .screenshot-img {{ display: block; width: auto; height: auto; max-width: 100%; max-height: 600px; object-fit: contain; }}
        .click-marker {{
            position: absolute; width: 20px; height: 20px;
            background-color: rgba(255, 0, 0, 0.6); border: 2px solid white;
            border-radius: 50%; transform: translate(-50%, -50%); z-index: 10;
            pointer-events: none; box-shadow: 0 2px 4px rgba(0,0,0,0.3);
        }}
        .click-marker::before {{
            content: ''; position: absolute; top: 50%; left: 50%; width: 4px; height: 4px;
            background-color: white; border-radius: 50%; transform: translate(-50%, -50%);
        }}
        .double-tap-marker {{
            position: absolute; width: 24px; height: 24px;
            background-color: rgba(33, 150, 243, 0.6); border: 2px solid white;
            border-radius: 50%; transform: translate(-50%, -50%); z-index: 10;
            pointer-events: none; box-shadow: 0 0 0 4px rgba(33, 150, 243, 0.3);
        }}
        .double-tap-marker::before {{
            content: ''; position: absolute; top: 50%; left: 50%; width: 4px; height: 4px;
            background-color: white; border-radius: 50%; transform: translate(-50%, -50%);
        }}
        .long-press-marker {{
            position: absolute; width: 30px; height: 30px;
            background-color: rgba(156, 39, 176, 0.6); border: 2px solid white;
            border-radius: 50%; transform: translate(-50%, -50%); z-index: 10;
            pointer-events: none; box-shadow: 0 0 10px rgba(156, 39, 176, 0.5);
        }}
        .long-press-marker::before {{
            content: ''; position: absolute; top: 50%; left: 50%; width: 6px; height: 6px;
            background-color: white; border-radius: 50%; transform: translate(-50%, -50%);
        }}
        .swipe-arrow {{
            position: absolute; width: 4px; height: 60px;
            background-color: rgba(33, 150, 243, 0.8); z-index: 9;
            pointer-events: none; transform-origin: top center; border-radius: 2px;
        }}
        .swipe-arrow::after {{
            content: ''; position: absolute; bottom: -10px; left: 50%;
            transform: translateX(-50%); border-left: 6px solid transparent;
            border-right: 6px solid transparent; border-top: 10px solid rgba(33, 150, 243, 0.8);
        }}
        .drag-arrow {{
            position: absolute; width: 4px; height: 60px;
            background-color: rgba(255, 152, 0, 0.8); z-index: 9;
            pointer-events: none; transform-origin: top center; border-radius: 2px;
        }}
        .drag-arrow::after {{
            content: ''; position: absolute; bottom: -10px; left: 50%;
            transform: translateX(-50%); border-left: 6px solid transparent;
            border-right: 6px solid transparent; border-top: 10px solid rgba(255, 152, 0, 0.8);
        }}
        .pinch-container {{ position: absolute; z-index: 9; pointer-events: none; }}
        .pinch-point {{
            width: 16px; height: 16px; background-color: rgba(156, 39, 176, 0.7);
            border: 2px solid white; border-radius: 50%; position: absolute;
            transform: translate(-50%, -50%);
        }}
        .pinch-line {{ position: absolute; height: 2px; background-color: rgba(156, 39, 176, 0.5); transform-origin: left center; }}
        .step-badge {{
            display: inline-block; background-color: #607D8B; color: white;
            padding: 2px 8px; border-radius: 10px; font-size: 11px; margin-left: 10px;
        }}
        .status-badge {{
            display: inline-block; padding: 4px 12px; border-radius: 15px; color: white;
            font-weight: bold; font-size: 12px; text-transform: uppercase;
            box-shadow: 0 2px 5px rgba(0,0,0,0.2); margin-left: 10px; vertical-align: middle;
        }}
        .status-pass {{ background-color: #4CAF50; }}
        .status-fail {{ background-color: #F44336; }}
        .status-unknown {{ background-color: #9E9E9E; }}
    </style>
</head>
<body>
    <div class="container">
        <h1>📊 执行报告</h1>
        <div class="meta">
            <div class="meta-item"><strong>测试用例:</strong> {gen.test_case}</div>
            <div class="meta-item"><strong>任务:</strong> {gen.task}</div>
            <div class="meta-item"><strong>开始时间:</strong> {gen.start_time.isoformat() if gen.start_time else "N/A"}</div>
            <div class="meta-item"><strong>结束时间:</strong> {gen.end_time.isoformat() if gen.end_time else "N/A"}</div>
            <div class="meta-item">
                <strong>Token消耗:</strong> {gen.total_tokens.get("total", 0)}
                <span style="font-size: 0.9em; color: #888;">
                    ({", ".join([f"{k}: {v}" for k, v in gen.total_tokens.items() if k != "total"])})
                </span>
                {token_breakdown_html}
            </div>
            <div class="meta-item"><strong>执行结果:</strong> {status_badge}</div>
            <div class="meta-item"><strong>总事件数:</strong> {len(gen.events)}</div>
        </div>
        <div class="timeline">
"""

    for event in gen.events:
        event_class = event.event_type.value.split("_")[0]
        html_content += f"""
            <div class="event {event_class}">
                <div class="event-header">
                    <span class="event-type {event_class}">{event.event_type.value}</span>
                    {f'<span class="step-badge">Step {event.step_number}</span>' if event.step_number else ""}
                    <span class="event-time">{event.timestamp.strftime("%H:%M:%S.%f")[:-3]}</span>
                </div>
                <div class="event-content">{event.content}</div>
"""
        if event.data:
            html_content += f"""
                <div class="event-data">{json.dumps(event.data, ensure_ascii=False, indent=2)}</div>
"""
        if event.screenshot_path:
            filename = os.path.basename(event.screenshot_path)
            marker_html = ""
            if event.event_type == EventType.GLM_ACTION and event.data and "action" in event.data:
                action = event.data["action"]
                screen_width = event.data.get("screen_width")
                screen_height = event.data.get("screen_height")
                if screen_width and screen_height:
                    action_name = action.get("action")
                    if action_name in ["Tap", "tap", "click"]:
                        element = action.get("element")
                        if element and isinstance(element, list) and len(element) == 2:
                            x, y = element
                            marker_html = f'<div class="click-marker" style="left: {(x / screen_width) * 100}%; top: {(y / screen_height) * 100}%;" title="Tap: {x},{y}"></div>'
                    elif action_name in ["Double Tap", "double_tap"]:
                        element = action.get("element")
                        if element and isinstance(element, list) and len(element) == 2:
                            x, y = element
                            marker_html = f'<div class="double-tap-marker" style="left: {(x / screen_width) * 100}%; top: {(y / screen_height) * 100}%;" title="Double Tap: {x},{y}"></div>'
                    elif action_name in ["Long Press", "long_press"]:
                        element = action.get("element")
                        if element and isinstance(element, list) and len(element) == 2:
                            x, y = element
                            marker_html = f'<div class="long-press-marker" style="left: {(x / screen_width) * 100}%; top: {(y / screen_height) * 100}%;" title="Long Press: {x},{y}"></div>'
                    elif action_name in ["Swipe", "swipe"]:
                        start = action.get("start")
                        end = action.get("end")
                        if start and end:
                            sx, sy = start
                            ex, ey = end
                            dx = ex - sx
                            dy = ey - sy
                            # 箭头元素 0° 时指向屏幕下方，而 atan2 以 +x 为 0°，需补偿 90° 基准差
                            angle = math.degrees(math.atan2(dy, dx)) - 90
                            distance = math.sqrt(dx * dx + dy * dy)
                            marker_html = (
                                f'<div class="click-marker" style="left: {(sx / screen_width) * 100}%; top: {(sy / screen_height) * 100}%; background-color: rgba(0,255,0,0.7);" title="Swipe Start: {sx},{sy}"></div>'
                                f'<div class="click-marker" style="left: {(ex / screen_width) * 100}%; top: {(ey / screen_height) * 100}%;" title="Swipe End: {ex},{ey}"></div>'
                                f'<div class="swipe-arrow" style="left: {(sx / screen_width) * 100}%; top: {(sy / screen_height) * 100}%; height: {max(0.5, distance / screen_height * 100)}%; transform: translateX(-50%) rotate({angle}deg);"></div>'
                            )
                    elif action_name in ["Drag", "drag"]:
                        start = action.get("start")
                        end = action.get("end")
                        if start and end:
                            sx, sy = start
                            ex, ey = end
                            dx = ex - sx
                            dy = ey - sy
                            # 箭头元素 0° 时指向屏幕下方，而 atan2 以 +x 为 0°，需补偿 90° 基准差
                            angle = math.degrees(math.atan2(dy, dx)) - 90
                            distance = math.sqrt(dx * dx + dy * dy)
                            marker_html = (
                                f'<div class="click-marker" style="left: {(sx / screen_width) * 100}%; top: {(sy / screen_height) * 100}%; background-color: rgba(255,152,0,0.7);" title="Drag Start: {sx},{sy}"></div>'
                                f'<div class="click-marker" style="left: {(ex / screen_width) * 100}%; top: {(ey / screen_height) * 100}%; background-color: rgba(255,152,0,0.7);" title="Drag End: {ex},{ey}"></div>'
                                f'<div class="drag-arrow" style="left: {(sx / screen_width) * 100}%; top: {(sy / screen_height) * 100}%; height: {max(0.5, distance / screen_height * 100)}%; transform: translateX(-50%) rotate({angle}deg);"></div>'
                            )
                    elif action_name in ["Pinch In", "pinch_in", "Pinch Out", "pinch_out"]:
                        rect = action.get("rect")
                        if rect and isinstance(rect, list) and len(rect) == 4:
                            left, top, right, bottom = rect
                            center_x = ((left + right) / 2 / screen_width) * 100
                            center_y = ((top + bottom) / 2 / screen_height) * 100
                            pinch_direction = "缩小" if action_name in ["Pinch In", "pinch_in"] else "放大"
                            direction = action.get("direction", "diagonal")
                            if direction == "horizontal":
                                marker_html = (
                                    f'<div class="pinch-container" style="left: {(left / screen_width) * 100}%; top: {(top / screen_height) * 100}%; width: {(right - left) / screen_width * 100}%; height: {(bottom - top) / screen_height * 100}%;">'
                                    f'<div class="pinch-point" style="left: 0%; top: 50%;" title="左手指起始位置"></div>'
                                    f'<div class="pinch-point" style="left: 100%; top: 50%;" title="右手指起始位置"></div>'
                                    f'<div class="pinch-line" style="left: 10%; top: 50%; width: 80%;"></div>'
                                    f"</div>"
                                    f'<div class="screenshot-label" style="position: absolute; left: {center_x}%; top: {center_y}%; transform: translate(-50%, -50%); background-color: rgba(156,39,176,0.8); color: white; padding: 4px 8px; border-radius: 4px; font-size: 11px;">Pinch {pinch_direction} (水平)</div>'
                                )
                            else:
                                marker_html = (
                                    f'<div class="pinch-container" style="left: {(left / screen_width) * 100}%; top: {(top / screen_height) * 100}%; width: {(right - left) / screen_width * 100}%; height: {(bottom - top) / screen_height * 100}%;">'
                                    f'<div class="pinch-point" style="left: 0%; top: 0%;" title="左上手指起始位置"></div>'
                                    f'<div class="pinch-point" style="left: 100%; top: 100%;" title="右下手指起始位置"></div>'
                                    f'<div class="pinch-line" style="left: 10%; top: 10%; width: 80%; transform: rotate(45deg);"></div>'
                                    f"</div>"
                                    f'<div class="screenshot-label" style="position: absolute; left: {center_x}%; top: {center_y}%; transform: translate(-50%, -50%); background-color: rgba(156,39,176,0.8); color: white; padding: 4px 8px; border-radius: 4px; font-size: 11px;">Pinch {pinch_direction} (对角)</div>'
                                )
            html_content += f"""
                <div class="screenshot-container">
                    <div class="screenshot-label">📸 截图</div>
                    <div style="position: relative;">
                        <img class="screenshot-img" src="screenPath/{filename}" alt="Screenshot" loading="lazy">
                        {marker_html}
                    </div>
                </div>
"""
        html_content += """
            </div>
"""
    html_content += """
        </div>
    </div>
</body>
</html>
"""
    return html_content


def render_markdown(gen: ReportGenerator) -> str:
    """生成 Markdown 报告。"""
    md_content = f"""# 执行报告

## 任务信息
- **测试用例**: {gen.test_case}
- **任务名称**: {gen.task}
- **开始时间**: {gen.start_time.isoformat() if gen.start_time else "N/A"}
- **结束时间**: {gen.end_time.isoformat() if gen.end_time else "N/A"}
- **Token消耗**: {gen.total_tokens.get("total", 0)} ({", ".join([f"{k}: {v}" for k, v in gen.total_tokens.items() if k != "total"])})
- **总事件数**: {len(gen.events)}

## 执行时间线

"""

    for event in gen.events:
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
**时间**: {event.timestamp.strftime("%H:%M:%S.%f")[:-3]}
{f"**步骤**: {event.step_number}" if event.step_number else ""}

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


def render_json(gen: ReportGenerator) -> str:
    """生成 JSON 报告。"""
    report_data = {
        "test_case": gen.test_case,
        "task": gen.task,
        "start_time": gen.start_time.isoformat() if gen.start_time else None,
        "end_time": gen.end_time.isoformat() if gen.end_time else None,
        "total_tokens": gen.total_tokens,
        "events": [event.to_dict() for event in gen.events],
    }
    return json.dumps(report_data, ensure_ascii=False, indent=2)
