"""
报告服务

负责报告数据的解析、查询和处理。
"""

import json
import re
from pathlib import Path
from typing import Optional
from logger import logger


def _norm_coord(v) -> float:
    v = float(v)
    return v if 0 <= v <= 1 else v / 1000


class ReportService:
    """报告服务"""
    
    def get_case_report_dir(self, plan_id: str, exec_index: int, plans_store: dict) -> Optional[Path]:
        """获取用例报告目录"""
        plan = plans_store[plan_id]
        task_dir = plan.get("task_dir")
        
        if not task_dir:
            return None
        
        # 从当前执行状态获取
        if plan.get("current_exec_index") == exec_index:
            current_dir = plan.get("current_case_dir", "")
            if current_dir and Path(current_dir).exists():
                return Path(current_dir)
        
        # 从结果文件获取
        jsonl_file = Path(task_dir) / "task_results.jsonl"
        if jsonl_file.exists():
            with open(jsonl_file, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    
                    try:
                        item = json.loads(line)
                        if item.get("exec_index") == exec_index:
                            report_dir = item.get("report_dir", "")
                            if report_dir and Path(report_dir).exists():
                                return Path(report_dir)
                    except json.JSONDecodeError:
                        continue
        
        return None
    
    def parse_agent_log(self, log_path: Path, screenshot_url_prefix: str) -> dict:
        """解析agent.log文件，生成结构化的执行事件数据"""
        logger.info(f"解析日志文件：{log_path}")
        
        with open(log_path, "r", encoding="utf-8") as f:
            raw = f.read()
        
        events = []
        step = 0
        report_subdir = log_path.parent
        screen_dir = report_subdir / "screenPath"
        
        # 加载截图文件，按步骤号分组
        screenshot_files = []
        screenshots_by_step = {}
        if screen_dir.exists():
            for f in screen_dir.glob("*.jpeg"):
                m = re.search(r'step_(\d+)_(\d{8})_(\d{6})_(\d{6})', f.name)
                if m:
                    step_num = int(m.group(1))
                    time_str = m.group(3)
                    ts = int(time_str)
                    screenshot_files.append((ts, step_num, f.name))
                    if step_num not in screenshots_by_step:
                        screenshots_by_step[step_num] = []
                    screenshots_by_step[step_num].append((ts, f.name))
            screenshot_files.sort(key=lambda x: x[0])
            for step_num in screenshots_by_step:
                screenshots_by_step[step_num].sort(key=lambda x: x[0])
        
        def _log_ts(line: str) -> int:
            """提取日志行的时间戳"""
            m = re.match(r'(\d{2}):(\d{2}):(\d{2})[,.](\d{3})', line[11:])
            if m:
                return int(m.group(1) + m.group(2) + m.group(3))
            return 0
        
        def _closest_screenshot_for_step(step_num: int, target_ts: int, used: set) -> Optional[str]:
            """查找指定步骤中最接近的截图"""
            if step_num not in screenshots_by_step:
                return None
            
            best = None
            best_diff = float('inf')
            
            for ts, name in screenshots_by_step[step_num]:
                if name in used:
                    continue
                diff = abs(ts - target_ts)
                if diff < best_diff:
                    best_diff = diff
                    best = name
            
            if best and best_diff <= 5000:
                return best
            return None
        
        used_screenshots = set()
        inject_events = []
        tool_start_events = []
        tool_end_events = []
        
        lines = raw.split("\n")
        i = 0
        
        while i < len(lines):
            line = lines[i]
            
            # 解析不同类型的事件
            reasoning_match = re.search(r'\[SingleAgent\] Reasoning: (.*)', line)
            if reasoning_match:
                content_parts = [reasoning_match.group(1)]
                i += 1
                while i < len(lines):
                    next_line = lines[i]
                    if re.match(r'\d{4}-\d{2}-\d{2}', next_line) and '[SingleAgent]' in next_line:
                        break
                    content_parts.append(next_line)
                    i += 1
                content = "\n".join(content_parts).rstrip()
                if content.endswith("..."):
                    content = content[:-3].rstrip()
                step += 1
                events.append({
                    "event_type": "planner_thinking",
                    "content": content,
                    "step_number": step,
                    "timestamp": line[:23] if len(line) > 23 else "",
                    "data": None,
                    "screenshot_url": None,
                })
                continue
            
            tool_match = re.search(r'\[SingleAgent\] Tool: (\w+) args: (.+)', line)
            if tool_match:
                tool_name = tool_match.group(1)
                args_str = tool_match.group(2)
                try:
                    import ast
                    args = ast.literal_eval(args_str)
                except Exception:
                    args = {"raw": args_str}
                events.append({
                    "event_type": "planner_tool_call",
                    "content": f"Called: {tool_name}",
                    "step_number": step,
                    "timestamp": line[:23] if len(line) > 23 else "",
                    "data": {"tool_name": tool_name, "arguments": args},
                    "screenshot_url": None,
                })
                i += 1
                continue
            
            calling_match = re.search(r'\[SingleAgent\] Calling tool: (\w+)', line)
            if calling_match:
                tool_name = calling_match.group(1)
                data = {"tool_name": tool_name, "action": tool_name}
                for prev_ev in reversed(events):
                    if prev_ev.get("event_type") == "planner_tool_call" and prev_ev.get("data", {}).get("tool_name") == tool_name:
                        prev_args = prev_ev["data"].get("arguments", {})
                        if tool_name in ("click", "double_click", "long_press", "long_click"):
                            if "pos" in prev_args and isinstance(prev_args["pos"], (list, tuple)) and len(prev_args["pos"]) >= 2:
                                data["point"] = [_norm_coord(prev_args["pos"][0]), _norm_coord(prev_args["pos"][1])]
                            elif "x" in prev_args and "y" in prev_args:
                                data["point"] = [_norm_coord(prev_args["x"]), _norm_coord(prev_args["y"])]
                        elif tool_name == "swipe":
                            if "start" in prev_args and isinstance(prev_args["start"], (list, tuple)) and len(prev_args["start"]) >= 2:
                                data["start"] = [_norm_coord(prev_args["start"][0]), _norm_coord(prev_args["start"][1])]
                            elif "start_x" in prev_args and "start_y" in prev_args:
                                data["start"] = [_norm_coord(prev_args["start_x"]), _norm_coord(prev_args["start_y"])]
                            if "end" in prev_args and isinstance(prev_args["end"], (list, tuple)) and len(prev_args["end"]) >= 2:
                                data["end"] = [_norm_coord(prev_args["end"][0]), _norm_coord(prev_args["end"][1])]
                            elif "end_x" in prev_args and "end_y" in prev_args:
                                data["end"] = [_norm_coord(prev_args["end_x"]), _norm_coord(prev_args["end_y"])]
                        break
                ev = {
                    "event_type": "mcp_tool_start",
                    "content": f"Starting: {tool_name}",
                    "step_number": step,
                    "timestamp": line[:23] if len(line) > 23 else "",
                    "data": data,
                    "screenshot_url": None,
                    "_ts": _log_ts(line),
                }
                events.append(ev)
                tool_start_events.append(ev)
                i += 1
                continue
            
            result_match = re.search(r'\[SingleAgent\] Tool (\w+) result: (.+)', line)
            if result_match:
                tool_name = result_match.group(1)
                result_str = result_match.group(2)
                ev = {
                    "event_type": "mcp_tool_end",
                    "content": f"Completed: {tool_name}",
                    "step_number": step,
                    "timestamp": line[:23] if len(line) > 23 else "",
                    "data": {"tool_name": tool_name, "result": result_str},
                    "screenshot_url": None,
                    "_ts": _log_ts(line),
                }
                events.append(ev)
                tool_end_events.append(ev)
                i += 1
                continue
            
            inject_match = re.search(r'\[SingleAgent\] Injected screenshot', line)
            if inject_match:
                ev = {
                    "event_type": "planner_observation",
                    "content": "Current Screen Observation",
                    "step_number": step + 1,
                    "timestamp": line[:23] if len(line) > 23 else "",
                    "data": None,
                    "screenshot_url": None,
                    "_ts": _log_ts(line),
                }
                events.append(ev)
                inject_events.append(ev)
                i += 1
                continue
            
            i += 1
        
        # 匹配截图：按步骤号和时间顺序匹配
        # 每个 step_N 有3张截图：观察、操作前、操作后
        # observation → step_N 第1张（观察当前状态）
        # tool_start → step_N 第2张（操作前）
        # tool_end → step_N 第3张（操作后结果）
        
        # 1. observation 取 step_N 的第1张（观察）
        for ev in inject_events:
            step_num = ev["step_number"]
            if step_num in screenshots_by_step:
                for ts, fname in screenshots_by_step[step_num]:
                    if fname not in used_screenshots:
                        ev["screenshot_url"] = f"{screenshot_url_prefix}/{fname}"
                        used_screenshots.add(fname)
                        break
        
        # 2. tool_start 取 step_N 的第2张（操作前，跳过已用的第1张）
        for ev in tool_start_events:
            step_num = ev["step_number"]
            if step_num in screenshots_by_step:
                count = 0
                for ts, fname in screenshots_by_step[step_num]:
                    if fname not in used_screenshots:
                        count += 1
                        if count == 1:
                            ev["screenshot_url"] = f"{screenshot_url_prefix}/{fname}"
                            used_screenshots.add(fname)
                            break
        
        # 3. tool_end 取 step_N 的第3张（操作后，最晚的截图）
        for ev in tool_end_events:
            step_num = ev["step_number"]
            if step_num in screenshots_by_step:
                for ts, fname in reversed(screenshots_by_step[step_num]):
                    if fname not in used_screenshots:
                        ev["screenshot_url"] = f"{screenshot_url_prefix}/{fname}"
                        used_screenshots.add(fname)
                        break
        
        # 清理临时字段
        for ev in events:
            ev.pop("_ts", None)
        
        return {
            "test_case": "",
            "task": "",
            "start_time": None,
            "end_time": None,
            "total_tokens": {
                "total": 0, "input_tokens": 0, "output_tokens": 0,
                "reasoning_tokens": 0, "cached_tokens": 0, "sources": {}
            },
            "events": events,
        }