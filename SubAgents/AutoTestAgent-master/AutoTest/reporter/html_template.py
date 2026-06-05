"""HTML template generator for test reports."""

import json
import os
import re
from datetime import datetime


def generate_html_from_json(json_data: str | dict, screenshot_dir: str = "screenPath") -> str:
    """
    Generate new-style HTML report from JSON data.
    
    Args:
        json_data: JSON string or dict containing report data
        screenshot_dir: Directory path for screenshots
    
    Returns:
        HTML string with card-based layout
    """
    if isinstance(json_data, str):
        data = json.loads(json_data)
    else:
        data = json_data
    
    test_case = data.get("test_case", "")
    task = data.get("task", "")
    start_time_str = data.get("start_time")
    end_time_str = data.get("end_time")
    total_tokens = data.get("total_tokens", {"total": 0})
    step_tokens = data.get("step_tokens", [])
    events_data = data.get("events", [])
    
    start_time = datetime.fromisoformat(start_time_str) if start_time_str else None
    end_time = datetime.fromisoformat(end_time_str) if end_time_str else None
    
    status = _determine_status(events_data)
    duration = _calculate_duration(start_time, end_time)
    total_steps, step_titles = _extract_step_info(events_data)
    token_display = _format_tokens(total_tokens)
    token_tooltip = _format_token_tooltip(total_tokens)
    
    return _build_html(
        test_case=test_case,
        task=task,
        status=status,
        duration=duration,
        total_steps=total_steps,
        step_titles=step_titles,
        token_display=token_display,
        token_tooltip=token_tooltip,
        start_time=start_time,
        end_time=end_time,
        events_data=events_data,
        screenshot_dir=screenshot_dir,
        step_tokens=step_tokens
    )


def _determine_status(events_data: list) -> str:
    for event in events_data:
        if event.get("event_type") == "task_end":
            content = event.get("content", "")
            if "通过" in content and "不通过" not in content:
                return "PASS"
            elif "不通过" in content or "Error:" in content:
                return "FAIL"
    return "UNKNOWN"


def _calculate_duration(start_time: datetime | None, end_time: datetime | None) -> str:
    if start_time and end_time:
        delta = end_time - start_time
        seconds = int(delta.total_seconds())
        return f"{seconds // 60}:{seconds % 60:02d}"
    return ""


def _format_tokens(total_tokens: dict) -> str:
    """格式化 Token 显示：总量数字，hover 显示明细"""
    from AutoTest.utils.utils import format_token_display
    total = total_tokens.get("total", 0)
    return format_token_display(total)


def _format_token_tooltip(total_tokens: dict) -> str:
    """格式化 Token hover tooltip 明细"""
    input_t = total_tokens.get("input_tokens", 0)
    output_t = total_tokens.get("output_tokens", 0)
    reasoning_t = total_tokens.get("reasoning_tokens", 0)
    cached_t = total_tokens.get("cached_tokens", 0)
    parts = [f"输入: {input_t}", f"输出: {output_t}"]
    if reasoning_t > 0:
        parts.append(f"推理: {reasoning_t}")
    if cached_t > 0:
        parts.append(f"缓存: {cached_t}")
    sources = total_tokens.get("sources", {})
    if sources:
        src_parts = [f"{k}: {v.get('total', 0)}" for k, v in sources.items()]
        parts.append(f"来源: {', '.join(src_parts)}")
    return " | ".join(parts)


def _extract_step_info(events_data: list) -> tuple[int, dict]:
    step_titles = {}
    step_counter = 0
    
    def _get_step_title(tool: str, args: dict) -> str:
        if tool == "start_app":
            app_name = args.get("app_name") or args.get("name", "")
            return f"启动{app_name or '应用'}"
        elif tool == "chat":
            return args.get("message", "")
        elif "log" in args:
            return args["log"]
        else:
            return tool
    
    for event in events_data:
        evt_type = event.get("event_type", "")
        
        if evt_type == "planner_observation":
            step_counter += 1
        
        if evt_type == "planner_tool_call" and step_counter > 0:
            evt_data = event.get("data", {})
            tool = evt_data.get("tool_name", "")
            args = evt_data.get("arguments", {})
            step_titles[step_counter] = _get_step_title(tool, args)
    
    total_steps = step_counter
    return total_steps, step_titles


def _build_html(**kwargs) -> str:
    test_case = kwargs["test_case"]
    status = kwargs["status"]
    duration = kwargs["duration"]
    total_steps = kwargs["total_steps"]
    step_titles = kwargs["step_titles"]
    token_display = kwargs["token_display"]
    token_tooltip = kwargs.get("token_tooltip", "")
    start_time = kwargs["start_time"]
    end_time = kwargs["end_time"]
    events_data = kwargs["events_data"]
    screenshot_dir = kwargs["screenshot_dir"]
    step_tokens = kwargs.get("step_tokens", [])
    
    status_class = f"status-{status.lower()}"
    step_nav_items = [(i, step_titles.get(i, f"步骤{i}")) for i in range(1, total_steps + 1) if step_titles.get(i)]
    
    steps = _group_events_by_step(events_data)
    
    step_tokens_map: dict[int, dict] = {}
    for st in step_tokens:
        step_num = st.get("step")
        if step_num is not None:
            step_tokens_map[step_num] = st
    
    planner_end_content = ""
    for e in events_data:
        if e.get("event_type") == "planner_end":
            planner_end_content = e.get("content", "")
            data = e.get("data", {})
            if data.get("output"):
                planner_end_content = data.get("output", "")
            break
    
    html = _get_html_header(test_case)
    html += _get_sidebar(status, status_class, duration, total_steps, token_display, token_tooltip, step_nav_items)
    html += _get_main_content_start(test_case, step_nav_items)
    html += _get_task_start_card(events_data, start_time)
    
    sorted_steps = sorted(steps.keys())
    for step_num in sorted_steps:
        html += _get_step_card(
            step_num=step_num,
            step_events=steps[step_num],
            step_titles=step_titles,
            screenshot_dir=screenshot_dir,
            is_last_step=False,
            status=None,
            end_time=None,
            result_content=None,
            step_token=step_tokens_map.get(step_num)
        )
    
    if sorted_steps:
        html += _get_task_end_card(status, end_time, planner_end_content)
    else:
        html += _get_task_end_card(status, end_time)
    
    html += _get_html_footer()
    
    return html


def _group_events_by_step(events_data: list) -> dict:
    steps = {}
    current_step = None
    step_counter = 0
    
    for event in events_data:
        evt_type = event.get("event_type", "")
        if evt_type in ["task_start", "task_end", "planner_start", "planner_end"]:
            continue
        
        # planner_observation starts a new step
        if evt_type == "planner_observation":
            step_counter += 1
            current_step = step_counter
            if current_step not in steps:
                steps[current_step] = []
            steps[current_step].append(event)
            continue
        
        # Other events belong to current step
        if current_step is not None:
            steps[current_step].append(event)
    
    return steps


def _get_html_header(test_case: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>测试报告 - {test_case}</title>
    <style>
        *{{margin:0;padding:0;box-sizing:border-box}}
        body{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif;background:#f8fafc;color:#1e293b;line-height:1.6}}
        .sidebar{{width:260px;background:#fff;height:100vh;position:fixed;left:0;top:0;overflow-y:auto;border-right:1px solid #e2e8f0;padding:20px}}
        .sidebar-title{{font-size:16px;font-weight:700;color:#0f172a;padding-bottom:16px;border-bottom:2px solid #3b82f6;margin-bottom:20px}}
        .metrics{{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:20px}}
        .metric{{padding:16px;border-radius:12px;background:linear-gradient(135deg,#3b82f6,#2563eb);color:#fff}}
        .metric.pass{{background:linear-gradient(135deg,#22c55e,#16a34a)}}
        .metric.fail{{background:linear-gradient(135deg,#ef4444,#dc2626)}}
        .metric-label{{font-size:12px;opacity:.9}}
        .metric-value{{font-size:20px;font-weight:700;margin-top:4px}}
        .nav-title{{font-size:12px;color:#64748b;margin-bottom:12px;font-weight:600}}
        .nav-item{{padding:10px 12px;margin-bottom:4px;border-radius:8px;cursor:pointer;font-size:14px;color:#475569;background:#f1f5f9;transition:background .15s;overflow:hidden;text-overflow:ellipsis;position:relative}}
        .nav-item:hover{{background:#e2e8f0}}
        .nav-item[title]:hover::after{{content:attr(title);position:absolute;left:calc(100% + 8px);top:50%;transform:translateY(-50%);background:#1e293b;color:#fff;padding:8px 12px;border-radius:6px;font-size:13px;white-space:pre-wrap;max-width:300px;z-index:100;box-shadow:0 4px 12px rgba(0,0,0,.2)}}
        .nav-item.active{{background:#3b82f6;color:#fff}}
        .main{{margin-left:260px;padding:30px;min-height:100vh}}
        .header{{margin-bottom:30px}}
        .title{{font-size:24px;font-weight:700;color:#0f172a;margin-bottom:8px}}
        .subtitle{{font-size:14px;color:#64748b}}
        .summary{{background:#fff;border-radius:16px;padding:24px;border:1px solid #e2e8f0;margin-bottom:30px}}
        .summary-title{{font-size:14px;font-weight:700;color:#0f172a;margin-bottom:16px;padding-bottom:12px;border-bottom:1px solid #e2e8f0}}
        .summary-steps{{display:flex;flex-wrap:wrap;gap:12px}}
        .summary-step{{padding:8px 16px;background:#f1f5f9;border-radius:8px;font-size:13px;color:#475569}}
        .step-card{{background:#fff;border-radius:16px;margin-bottom:20px;border:1px solid #e2e8f0;overflow:hidden}}
        .step-header{{padding:16px 24px;background:linear-gradient(135deg,#3b82f6,#2563eb);color:#fff;display:flex;align-items:center}}
        .step-header.start{{background:linear-gradient(135deg,#64748b,#475569)}}
        .step-header.end{{background:linear-gradient(135deg,#22c55e,#16a34a)}}
        .step-num{{width:32px;height:32px;line-height:32px;text-align:center;background:rgba(255,255,255,.2);border-radius:8px;font-weight:700;margin-right:12px}}
        .step-name{{font-size:16px;font-weight:600;flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
        .step-time{{font-size:12px;opacity:.8;margin-left:12px}}
        .step-body{{padding:20px 24px}}
        .step-grid{{display:grid;grid-template-columns:1fr 1fr;gap:20px}}
        .step-bottom{{display:grid;grid-template-columns:1fr 1fr;gap:20px;margin-top:16px;padding-top:16px;border-top:1px solid #e2e8f0}}
        .section{{margin-bottom:0}}
        .section-title{{font-size:13px;font-weight:700;color:#0f172a;margin-bottom:12px;padding-left:12px;border-left:3px solid #3b82f6}}
        .section-title.glm{{border-left-color:#f59e0b}}
        .section-title.result{{border-left-color:#22c55e}}
        .event{{padding:14px 18px;margin-bottom:12px;background:#f8fafc;border-radius:10px;border-left:3px solid #cbd5e1}}
        .event.planner{{border-left-color:#3b82f6;background:#eff6ff}}
        .event.glm{{border-left-color:#22c55e;background:#f0fdf4}}
        .event.mcp{{border-left-color:#f59e0b;background:#fffbeb}}
        .event-head{{display:flex;justify-content:space-between;align-items:center;margin-bottom:8px}}
        .event-type{{font-size:11px;font-weight:600;color:#64748b;background:#e2e8f0;padding:2px 8px;border-radius:4px}}
        .event-time{{font-size:11px;color:#94a3b8}}
        .event-content{{font-size:14px;color:#334155;white-space:pre-wrap;word-break:break-word}}
        .event-data{{margin-top:12px;padding:12px;background:#1e293b;color:#e2e8f0;border-radius:8px;font-size:12px;font-family:Consolas,Monaco,monospace;overflow-x:auto}}
        .thinking{{padding:16px;background:#eff6ff;border-radius:10px;border:1px solid #bfdbfe;margin-bottom:12px}}
        .thinking.glm{{background:#fffbeb;border-color:#fde68a}}
        .thinking-label{{font-size:12px;font-weight:700;color:#3b82f6;margin-bottom:8px}}
        .thinking.glm .thinking-label{{color:#f59e0b}}
        .thinking-text{{font-size:14px;color:#334155;white-space:pre-wrap;word-break:break-word}}
        .screenshots{{display:flex;gap:12px;flex-wrap:wrap}}
        .screenshot{{border:1px solid #e2e8f0;border-radius:8px;overflow:hidden;background:#fff;max-width:180px}}
        .screenshot-label{{padding:6px 10px;background:#f1f5f9;font-size:11px;font-weight:600;color:#475569}}
        .screenshot-img{{width:100%;max-width:180px;display:block;cursor:pointer}}
        .marker{{position:absolute;width:20px;height:20px;background:rgba(255,0,0,.6);border:2px solid #fff;border-radius:50%;transform:translate(-50%,-50%);pointer-events:none;box-shadow:0 2px 4px rgba(0,0,0,.3)}}
        .marker::before{{content:'';position:absolute;top:50%;left:50%;width:4px;height:4px;background:#fff;border-radius:50%;transform:translate(-50%,-50%)}}
        .marker.start{{background:rgba(0,255,0,.7)}}
        .double-tap-marker{{position:absolute;width:24px;height:24px;background:rgba(33,150,243,.6);border:2px solid #fff;border-radius:50%;transform:translate(-50%,-50%);pointer-events:none;box-shadow:0 0 0 4px rgba(33,150,243,.3)}}
        .double-tap-marker::before{{content:'';position:absolute;top:50%;left:50%;width:4px;height:4px;background:#fff;border-radius:50%;transform:translate(-50%,-50%)}}
        .long-press-marker{{position:absolute;width:30px;height:30px;background:rgba(156,39,176,.6);border:2px solid #fff;border-radius:50%;transform:translate(-50%,-50%);pointer-events:none;box-shadow:0 0 10px rgba(156,39,176,.5)}}
        .long-press-marker::before{{content:'';position:absolute;top:50%;left:50%;width:6px;height:6px;background:#fff;border-radius:50%;transform:translate(-50%,-50%)}}
        .result-box{{padding:16px;background:#f0fdf4;border-radius:10px;border:1px solid #86efac;display:flex;align-items:center;gap:12px}}
        .result-icon{{font-size:20px;color:#22c55e}}
        .result-text{{font-size:14px;font-weight:600;color:#22c55e}}
        .status-badge{{display:inline-block;padding:10px 24px;border-radius:12px;font-size:16px;font-weight:700;color:#fff}}
        .status-pass{{background:#22c55e}}
        .status-fail{{background:#ef4444}}
        .status-unknown{{background:#64748b}}
        .end-box{{padding:40px;background:#f0fdf4;border-radius:16px;border:2px solid #22c55e;text-align:center}}
        .step-token-badge{{display:inline-block;padding:2px 10px;background:rgba(255,255,255,.2);border-radius:10px;font-size:12px;font-weight:600;margin-left:8px;cursor:default}}
        #floating-task-start{{position:fixed;top:20px;right:20px;width:320px;z-index:999;display:none;box-shadow:0 4px 20px rgba(0,0,0,.2);max-height:50vh;overflow-y:auto;background:#fff;border-radius:16px;border:1px solid #e2e8f0}}
    </style>
</head>
<body>
"""


def _get_sidebar(status, status_class, duration, total_steps, token_display, token_tooltip, step_nav_items) -> str:
    status_metric_class = "pass" if status == "PASS" else "fail" if status == "FAIL" else ""
    html = f"""    <div class="sidebar">
        <div class="sidebar-title">测试报告</div>
        <div class="metrics">
            <div class="metric {status_metric_class}"><div class="metric-label">状态</div><div class="metric-value">{status}</div></div>
            <div class="metric"><div class="metric-label">耗时</div><div class="metric-value">{duration}</div></div>
            <div class="metric"><div class="metric-label">步骤</div><div class="metric-value">{total_steps}</div></div>
            <div class="metric"><div class="metric-label">Token</div><div class="metric-value" title="{token_tooltip}">{token_display}</div></div>
        </div>
        <div class="nav-title">步骤导航</div>
        <div class="nav-item active" onclick="scrollToStep(0)">任务开始</div>
"""
    
    for idx, (step_num, title) in enumerate(step_nav_items):
        nav_idx = idx + 1
        display_num = idx + 1
        display_title = title[:30] + "..." if len(title) > 30 else title
        title_attr = f' title="{title}"'
        html += f'        <div class="nav-item"{title_attr} onclick="scrollToStep({nav_idx})">{display_num}. {display_title}</div>\n'
    
    html += f'        <div class="nav-item" onclick="scrollToStep({len(step_nav_items) + 1})">任务结果</div>\n'
    
    html += """    </div>
"""
    return html


def _get_main_content_start(test_case: str, step_nav_items: list) -> str:
    html = f"""    <div class="main">
        <div class="header">
            <div class="title">{test_case}</div>
            <div class="subtitle">自动化测试执行报告</div>
        </div>
        <div class="summary">
            <div class="summary-title">任务概览</div>
            <div class="summary-steps">
"""
    for idx, (step_num, title) in enumerate(step_nav_items):
        display_num = idx + 1
        display_title = title[:40] + "..." if len(title) > 40 else title
        html += f'                <div class="summary-step">Step {display_num}: {display_title}</div>\n'
    
    html += """            </div>
        </div>
"""
    return html


def _get_task_start_card(events_data: list, start_time: datetime | None) -> str:
    start_display = start_time.strftime('%H:%M:%S') if start_time else 'N/A'
    
    html = f"""        <div class="step-card" id="step-start">
            <div class="step-header start">
                <span class="step-num">></span>
                <span class="step-name">任务开始</span>
                <span class="step-time">{start_display}</span>
            </div>
            <div class="step-body">
"""
    
    for event in events_data:
        if event.get("event_type") in ["task_start", "planner_start"]:
            evt_type = event.get("event_type", "")
            evt_class = evt_type.split('_')[0]
            timestamp = _format_time(event.get("timestamp"))
            html += f"""                <div class="event {evt_class}">
                    <div class="event-head">
                        <span class="event-type">{evt_type}</span>
                        <span class="event-time">{timestamp}</span>
                    </div>
                    <div class="event-content">{event.get('content', '')}</div>
                </div>
"""
    
    html += """            </div>
        </div>
"""
    
    # 添加悬浮版本的卡片
    html += f"""        <div id="floating-task-start">
            <div class="step-header start" style="cursor:pointer;" onclick="document.getElementById('step-start').scrollIntoView({{behavior:'smooth'}});">
                <span class="step-num">></span>
                <span class="step-name">任务开始</span>
                <span class="step-time">{start_display}</span>
            </div>
            <div class="step-body">
"""
    
    for event in events_data:
        if event.get("event_type") in ["task_start", "planner_start"]:
            evt_type = event.get("event_type", "")
            evt_class = evt_type.split('_')[0]
            timestamp = _format_time(event.get("timestamp"))
            html += f"""                <div class="event {evt_class}">
                    <div class="event-head">
                        <span class="event-type">{evt_type}</span>
                        <span class="event-time">{timestamp}</span>
                    </div>
                    <div class="event-content">{event.get('content', '')}</div>
                </div>
"""
    
    html += """            </div>
        </div>
"""
    return html


def _format_step_token_badge(step_token: dict | None) -> str:
    from AutoTest.utils.utils import format_token_display
    if not step_token:
        return ""
    total = step_token.get("total_tokens", 0)
    display = format_token_display(total)
    input_t = step_token.get("input_tokens", 0)
    output_t = step_token.get("output_tokens", 0)
    cached_t = step_token.get("cached_tokens", 0)
    tooltip_parts = [f"输入: {input_t}", f"输出: {output_t}"]
    if cached_t > 0:
        tooltip_parts.append(f"缓存: {cached_t}")
    tooltip = " | ".join(tooltip_parts)
    return f'<span class="step-token-badge" title="{tooltip}">{display}</span>'


def _get_step_card(step_num: int, step_events: list, step_titles: dict, screenshot_dir: str, is_last_step: bool = False, status: str | None = None, end_time: datetime | None = None, result_content: str | None = None, step_token: dict | None = None) -> str:
    step_title = step_titles.get(step_num, f"步骤{step_num}")
    first_time = _format_time(step_events[0].get("timestamp"))
    last_time = _format_time(step_events[-1].get("timestamp"))
    
    if is_last_step:
        step_title = "任务结果"
    else:
        step_title = f"Step {step_num}: {step_title}"
    
    token_badge = _format_step_token_badge(step_token)
    
    html = f"""        <div class="step-card" id="step-{step_num}">
            <div class="step-header{' end' if is_last_step else ''}">
                <span class="step-num{'OK' if is_last_step else step_num}"></span>
                <span class="step-name">{step_title}</span>
                {token_badge}
                <span class="step-time">{first_time} ~ {last_time}</span>
            </div>
            <div class="step-body">
                <div class="step-grid">
"""
    
    planner_events = [e for e in step_events if e.get("event_type", "").startswith("planner")]
    glm_events = [e for e in step_events if e.get("event_type", "").startswith("model")]
    mcp_events = [e for e in step_events if e.get("event_type", "").startswith("mcp")]
    
    html += _get_planner_section(planner_events, step_events)
    html += _get_execution_section_top(glm_events, step_events)
    
    html += """                </div>
                <div class="step-bottom">
"""
    
    html += _get_screenshots_section(step_events)
    html += _get_execution_section_bottom(mcp_events, step_events, is_last_step=is_last_step, result_content=result_content, status=status)
    
    html += """                </div>
            </div>
        </div>
"""
    return html


def _get_planner_section(planner_events: list, step_events: list) -> str:
    thinking = ""
    tool_call_data = None
    
    for evt in planner_events:
        if evt.get("event_type") == "planner_thinking":
            thinking = evt.get("content", "")
        elif evt.get("event_type") == "planner_tool_call":
            tool_call_data = evt.get("data")
    
    html = """                    <div class="section">
                        <div class="section-title">Planner 规划</div>
"""
    
    if thinking:
        thinking_clean = re.sub(r'\n{2,}', '\n', thinking)
        thinking_short = thinking_clean[:400] + "..." if len(thinking_clean) > 400 else thinking_clean
        html += f"""                        <div class="thinking">
                            <div class="thinking-label">思考过程</div>
                            <div class="thinking-text">{thinking_short}</div>
                        </div>
"""
    
    if tool_call_data:
        tool_name = tool_call_data.get("tool_name", "")
        timestamp = _format_time(step_events[0].get("timestamp"))
        args = tool_call_data.get("arguments", {})
        
        if tool_name == "chat" and args.get("message"):
            display_content = args.get("message", "")
        elif args:
            display_content = json.dumps(args, ensure_ascii=False)
        else:
            display_content = ""
        
        display_content = display_content[:200] + "..." if len(display_content) > 200 else display_content
        
        html += f"""                        <div class="event planner">
                            <div class="event-head">
                                <span class="event-type">TOOL: {tool_name}</span>
                                <span class="event-time">{timestamp}</span>
                            </div>
                            <div class="event-content">{display_content}</div>
                        </div>
"""
    
    html += """                    </div>
"""
    return html


def _get_execution_section_top(glm_events: list, step_events: list) -> str:
    thinking = ""
    action_data = None
    
    for evt in glm_events:
        if evt.get("event_type") == "model_thinking":
            content = evt.get("content", "")
            match = re.search(r'<thinking>(.*?)</thinking>', content, re.DOTALL)
            if match:
                thinking = match.group(1).strip()
            else:
                thinking = content.split('\n\n')[0] if '\n\n' in content else content
        elif evt.get("event_type") == "model_action":
            action_data = evt.get("data")
    
    html = """                    <div class="section">
                        <div class="section-title glm">GLM 执行</div>
"""
    
    if thinking:
        thinking_clean = re.sub(r'\n{2,}', '\n', thinking)
        thinking_short = thinking_clean[:400] + "..." if len(thinking_clean) > 400 else thinking_clean
        html += f"""                        <div class="thinking glm">
                            <div class="thinking-label">推理过程</div>
                            <div class="thinking-text">{thinking_short}</div>
                        </div>
"""
    
    if action_data:
        action = action_data.get("action", {})
        action_type = action.get("action", "unknown")
        timestamp = _format_time(step_events[0].get("timestamp"))
        
        json_str = json.dumps(action, ensure_ascii=False, indent=2)
        json_str = json_str.replace('\\n', '\n').replace('\\t', '\t')
        
        html += f"""                        <div class="event glm">
                            <div class="event-head">
                                <span class="event-type">ACTION: {action_type}</span>
                                <span class="event-time">{timestamp}</span>
                            </div>
                            <div class="event-data">{json_str}</div>
                        </div>
"""
    
    html += """                    </div>
"""
    return html


def _get_execution_section_bottom(mcp_events: list, step_events: list, is_last_step: bool = False, result_content: str | None = None, status: str | None = None) -> str:
    mcp_result = None
    for evt in mcp_events:
        if evt.get("event_type") == "mcp_tool_end":
            mcp_result = evt.get("data")
    
    section_title = "最终判定" if is_last_step else "执行结果"
    status_class = f"status-{status.lower()}" if status else "status-unknown"
    
    html = f"""                    <div class="section">
                        <div class="section-title result">{section_title}</div>
"""
    
    if mcp_result:
        timestamp = _format_time(step_events[-1].get("timestamp"))
        success = mcp_result.get("success", False)
        result_text = "成功" if success else "完成"
        
        json_str = json.dumps(mcp_result, ensure_ascii=False, indent=2)
        json_str = json_str.replace('\\n', '\n').replace('\\t', '\t')
        
        html += f"""                        <div class="event mcp">
                            <div class="event-head">
                                <span class="event-type">状态: {result_text}</span>
                                <span class="event-time">{timestamp}</span>
                            </div>
                            <div class="event-data">{json_str}</div>
                        </div>
"""
    elif not is_last_step:
        html += """                        <div class="event">
                            <div class="event-content">无执行结果</div>
                        </div>
"""
    
    if is_last_step and result_content:
        html += f"""                        <div class="event planner" style="margin-top:12px{';border-top:1px solid #e2e8f0;padding-top:12px' if not mcp_result else ''}">
                            <div class="event-content">{result_content}</div>
                            <div style="margin-top:16px;text-align:center">
                                <span class="status-badge {status_class}">{status or 'UNKNOWN'}</span>
                            </div>
                        </div>
"""
    
    html += """                    </div>
"""
    return html


def _get_execution_section(glm_events: list, mcp_events: list, step_events: list) -> str:
    thinking = ""
    action_data = None
    
    for evt in glm_events:
        if evt.get("event_type") == "model_thinking":
            thinking = evt.get("content", "")
        elif evt.get("event_type") == "model_action":
            action_data = evt.get("data")
    
    html = """                <div class="section">
                    <div class="section-title glm">GLM 执行</div>
"""
    
    if thinking:
        thinking_short = thinking[:500] + "..." if len(thinking) > 500 else thinking
        html += f"""                    <div class="thinking glm">
                        <div class="thinking-label">推理过程</div>
                        <div class="thinking-text">{thinking_short}</div>
                    </div>
"""
    
    if action_data:
        action_type = action_data.get("action", {}).get("action", "unknown")
        timestamp = _format_time(step_events[0].get("timestamp"))
        html += f"""                    <div class="event glm">
                        <div class="event-head">
                            <span class="event-type">ACTION: {action_type}</span>
                            <span class="event-time">{timestamp}</span>
                        </div>
                        <div class="event-data">{json.dumps(action_data.get('action', {}), ensure_ascii=False, indent=2)}</div>
                    </div>
"""
    
    html += _get_screenshots_section(step_events)
    
    mcp_result = None
    for evt in mcp_events:
        if evt.get("event_type") == "mcp_tool_end":
            mcp_result = evt.get("data")
    
    if mcp_result:
        timestamp = _format_time(step_events[-1].get("timestamp"))
        html += f"""                    <div class="event mcp">
                        <div class="event-head">
                            <span class="event-type">执行结果</span>
                            <span class="event-time">{timestamp}</span>
                        </div>
                        <div class="event-data">{json.dumps(mcp_result, ensure_ascii=False, indent=2)}</div>
                    </div>
"""
    
    result_text = "执行成功" if mcp_result and mcp_result.get("success") else "执行完成"
    html += f"""                    <div class="result-box">
                        <span class="result-icon">OK</span>
                        <span class="result-text">{result_text}</span>
                    </div>
                </div>
"""
    return html


def _get_screenshots_section(step_events: list) -> str:
    screenshots = []
    seen_paths = set()
    
    action_event = None
    for evt in step_events:
        if evt.get("event_type") == "model_action":
            action_event = evt
            break
        elif evt.get("event_type") == "mcp_tool_start":
            action_event = evt
            break
    
    for evt in step_events:
        path = evt.get("screenshot_path")
        if path and path not in seen_paths:
            screenshots.append((evt, path))
            seen_paths.add(path)
    
    if not screenshots:
        return ""
    
    html = """                    <div class="screenshots">
"""
    
    for idx, (evt, path) in enumerate(screenshots[:4]):
        evt_type = evt.get("event_type", "")
        
        if evt_type == "planner_observation":
            label = "观察"
        elif evt_type == "model_action" or evt_type == "mcp_tool_start":
            label = "操作前"
        elif evt_type == "mcp_tool_end":
            label = "操作后"
        elif evt_type == "model_step_end":
            label = "操作后"
        else:
            label = f"截图{idx+1}"
        
        marker_html = ""
        if evt_type in ["model_action", "mcp_tool_start"] and action_event:
            marker_html = _generate_marker_html(action_event)
        
        img_src = _convert_screenshot_path(path)
        
        html += f"""                        <div class="screenshot">
                            <div class="screenshot-label">{label}</div>
                            <div style="position:relative">
                                <img class="screenshot-img" src="{img_src}" alt="Screenshot" loading="lazy">
                                {marker_html}
                            </div>
                        </div>
"""
    
    html += """                    </div>
"""
    return html


def _convert_screenshot_path(path: str) -> str:
    if not path:
        return ""
    filename = os.path.basename(path)
    parent_dir = os.path.basename(os.path.dirname(path))
    if parent_dir == "screenPath":
        return f"screenPath/{filename}"
    return path


def _generate_marker_html(event: dict) -> str:
    """根据事件数据生成截图上的操作标注 HTML。

    支持两种事件来源：
    - mcp_tool_start：Single Agent 模式，坐标为归一化百分比 (0~1)
    - glm_action：双层 Agent 模式，坐标可能是 relative (0~1000) 或绝对像素
    """
    evt_type = event.get("event_type", "")
    evt_data = event.get("data", {})

    # ── mcp_tool_start (Single Agent) ──────────────────────────
    if evt_type == "mcp_tool_start":
        action_type = evt_data.get("action", "")
        point = evt_data.get("point") or evt_data.get("pos")

        if action_type in ("click", "double_click", "long_press", "long_click") and point and len(point) == 2:
            left_pct = int(point[0] * 100)
            top_pct = int(point[1] * 100)
            marker_class = _pick_marker_class(action_type)
            title = f"{action_type}: {point[0]},{point[1]}"
            return f'<div class="{marker_class}" style="left:{left_pct}%;top:{top_pct}%" title="{title}"></div>'

        if action_type == "swipe":
            start = evt_data.get("start")
            end = evt_data.get("end")
            if start and end and len(start) == 2 and len(end) == 2:
                sl = int(start[0] * 100)
                st = int(start[1] * 100)
                el = int(end[0] * 100)
                et = int(end[1] * 100)
                return (
                    f'<div class="marker start" style="left:{sl}%;top:{st}%" title="Swipe Start: {start[0]},{start[1]}"></div>'
                    f'<div class="marker" style="left:{el}%;top:{et}%" title="Swipe End: {end[0]},{end[1]}"></div>'
                )

        return ""

    # ── glm_action (双层 Agent) ────────────────────────────────
    if evt_type != "model_action":
        return ""

    action = evt_data.get("action", {})
    screen_width = evt_data.get("screen_width")
    screen_height = evt_data.get("screen_height")

    if not screen_width or not screen_height:
        return ""

    action_name = action.get("action", "")
    coor_mode = action.get("coor_mode", "")

    def calc_pct(pos):
        x, y = pos
        if coor_mode == "relative":
            return int(x / 1000 * 100), int(y / 1000 * 100)
        return int(x / screen_width * 100), int(y / screen_height * 100)

    # 点击类操作
    if action_name in ("click", "Tap", "tap"):
        pos = action.get("pos") or action.get("element")
        if pos and len(pos) == 2:
            left_pct, top_pct = calc_pct(pos)
            return f'<div class="marker" style="left:{left_pct}%;top:{top_pct}%" title="Tap: {pos[0]},{pos[1]}"></div>'

    if action_name in ("Double Tap", "double_tap"):
        pos = action.get("pos") or action.get("element")
        if pos and len(pos) == 2:
            left_pct, top_pct = calc_pct(pos)
            return f'<div class="double-tap-marker" style="left:{left_pct}%;top:{top_pct}%" title="Double Tap: {pos[0]},{pos[1]}"></div>'

    if action_name in ("Long Press", "long_press", "long_click"):
        pos = action.get("pos") or action.get("element")
        if pos and len(pos) == 2:
            left_pct, top_pct = calc_pct(pos)
            return f'<div class="long-press-marker" style="left:{left_pct}%;top:{top_pct}%" title="Long Press: {pos[0]},{pos[1]}"></div>'

    # 滑动类操作
    if action_name in ("swipe", "Swipe", "drag"):
        start = action.get("start")
        end = action.get("end")
        if start and end and len(start) == 2 and len(end) == 2:
            sl, st = calc_pct(start)
            el, et = calc_pct(end)
            return (
                f'<div class="marker start" style="left:{sl}%;top:{st}%" title="Swipe Start: {start[0]},{start[1]}"></div>'
                f'<div class="marker" style="left:{el}%;top:{et}%" title="Swipe End: {end[0]},{end[1]}"></div>'
            )

    return ""


def _pick_marker_class(action_type: str) -> str:
    """根据操作类型选择对应的标注 CSS 类名。"""
    if action_type == "double_click":
        return "double-tap-marker"
    if action_type in ("long_press", "long_click"):
        return "long-press-marker"
    return "marker"


def _get_task_end_card(status: str, end_time: datetime | None, result_content: str | None = None) -> str:
    status_text = "测试通过" if status == "PASS" else "测试失败" if status == "FAIL" else "状态未知"
    status_class = f"status-{status.lower()}"
    end_display = end_time.strftime('%H:%M:%S') if end_time else 'N/A'
    
    result_html = ""
    if result_content:
        result_html = f"""                    <div class="event planner" style="margin-top:12px">
                        <div class="event-content">{result_content}</div>
                    </div>
"""
    
    return f"""        <div class="step-card" id="step-end">
            <div class="step-header end">
                <span class="step-num">OK</span>
                <span class="step-name">任务结果</span>
                <span class="step-time">{end_display}</span>
            </div>
            <div class="step-body">
                <div class="section">
                    <div class="section-title result">执行结果</div>
                    <div class="end-box">
                        <div style="font-size:18px;font-weight:700;color:#16a34a;margin-bottom:16px">{status_text}</div>
                        <span class="status-badge {status_class}">{status}</span>
                    </div>
                    {result_html}
                </div>
            </div>
        </div>
"""


def _get_html_footer() -> str:
    return """    </div>

    <script>
        const cards=document.querySelectorAll('.step-card');
        const navs=document.querySelectorAll('.nav-item');
        const stepStartCard=document.getElementById('step-start');
        const floatingTaskStart=document.getElementById('floating-task-start');
        
        function scrollToStep(n){
            if(cards[n]){
                cards[n].scrollIntoView({behavior:'smooth',block:'start'});
                cards[n].style.boxShadow='0 0 0 2px #3b82f6';
                setTimeout(()=>cards[n].style.boxShadow='',1500);
            }
            updateNavActive(n);
        }
        
        function updateNavActive(n){
            navs.forEach((e,i)=>e.classList.toggle('active',i===n));
        }
        
        function onScroll(){
            let activeIdx=0;
            for(let i=0;i<cards.length;i++){
                const rect=cards[i].getBoundingClientRect();
                if(rect.top<=150) activeIdx=i;
            }
            updateNavActive(activeIdx);
            
            // 控制悬浮任务开始卡片的显示/隐藏
            if(stepStartCard){
                const rect=stepStartCard.getBoundingClientRect();
                if(rect.bottom<0){
                    floatingTaskStart.style.display='block';
                }else{
                    floatingTaskStart.style.display='none';
                }
            }
        }
        
        window.addEventListener('scroll',onScroll);
        onScroll(); // 初始化一次
        
        document.querySelectorAll('.screenshot-img').forEach(img=>{
            img.onclick=function(){
                const overlay=document.createElement('div');
                overlay.style.cssText='position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,.9);display:flex;align-items:center;justify-content:center;z-index:9999;cursor:pointer';
                const largeImg=document.createElement('img');
                largeImg.src=this.src;
                largeImg.style.cssText='max-width:95%;max-height:95%;border-radius:8px';
                overlay.appendChild(largeImg);
                overlay.onclick=()=>overlay.remove();
                document.body.appendChild(overlay);
            };
        });
    </script>
</body>
</html>
"""


def _format_time(timestamp_str: str | None) -> str:
    if not timestamp_str:
        return 'N/A'
    try:
        dt = datetime.fromisoformat(timestamp_str)
        return dt.strftime('%H:%M:%S.%f')[:-4]
    except:
        return 'N/A'