"""
报告处理工具函数

提供测试报告的解析、检查、HTML服务等功能。
"""

import asyncio
import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Optional, Union
from fastapi.responses import HTMLResponse


def _serve_report_html(html_path: Path, base_href: str) -> HTMLResponse:
    """
    服务HTML报告，添加base标签
    
    读取HTML报告文件内容，在<head>标签中插入<base href="...">标签，
    以确保HTML中的相对路径资源能够正确加载。
    
    Args:
        html_path: HTML报告文件的路径
        base_href: base标签的href值，用于指定资源的基准路径
    
    Returns:
        HTMLResponse对象，包含修改后的HTML内容
    
    Example:
        >>> _serve_report_html(Path("report.html"), "/api/tasks/123/report/")
        HTMLResponse(content="<html><head><base href=\"/api/tasks/123/report/\">...")
    """
    content = html_path.read_text(encoding="utf-8")
    
    # 在<head>标签中插入base标签，处理两种情况：<head> 和 <head 属性>
    if "<head>" in content:
        content = content.replace("<head>", f'<head><base href="{base_href}">', 1)
    elif "<head " in content:
        content = content.replace("<head ", f'<head ><base href="{base_href}"', 1)
    
    return HTMLResponse(content=content)


def _check_case_result(case_dir: str) -> tuple[str, str]:
    """
    检查测试用例执行结果
    
    通过检查HTML报告和agent.log文件来确定测试用例的执行状态和失败原因。
    
    检查优先级：
    1. 首先查找HTML报告中的状态标识（PASS/FAIL）
    2. 如果没有HTML报告，则解析agent.log文件中的任务结果
    
    Args:
        case_dir: 测试用例报告目录路径
    
    Returns:
        tuple[str, str]: 状态和原因
            - 状态：'PASS'、'FAIL' 或 'UNKNOWN'
            - 原因：失败原因描述，通过时为空字符串
    
    Example:
        >>> _check_case_result("/path/to/case_dir")
        ("PASS", "")
        
        >>> _check_case_result("/path/to/fail_case")
        ("FAIL", "元素定位失败")
    """
    reason = ""
    
    # 遍历目录查找HTML报告文件
    for root, dirs, files in os.walk(case_dir):
        for f in files:
            # 只检查非优化版本的HTML报告
            if f.endswith('.html') and not f.endswith('_optimize.html'):
                html_path = os.path.join(root, f)
                try:
                    with open(html_path, 'r', encoding='utf-8') as fh:
                        content = fh.read()
                    
                    # 检查PASS状态标识
                    if 'status-pass">PASS' in content or '>PASS<' in content:
                        return 'PASS', ''
                    
                    # 检查FAIL状态标识
                    elif 'status-fail">FAIL' in content or '>FAIL<' in content:
                        # 提取失败原因（从failure-reason div中）
                        match = re.search(r'<div class="failure-reason[^"]*">.*?</div>', content, re.DOTALL)
                        if match:
                            reason = match.group(0)
                        return 'FAIL', reason or 'HTML报告显示失败'
                except Exception:
                    pass
    
    # 没有找到HTML报告，检查agent.log文件
    log_file = os.path.join(case_dir, 'agent.log')
    if not os.path.exists(log_file):
        # 在子目录中查找agent.log
        for root, dirs, files in os.walk(case_dir):
            for f in files:
                if f == 'agent.log':
                    log_file = os.path.join(root, f)
                    break
    
    if os.path.exists(log_file):
        try:
            with open(log_file, 'r', encoding='utf-8') as fh:
                content = fh.read()
            
            # 解析日志中的任务结果（格式：任务结果：通过/不通过）
            match = re.search(r"任务结果\s*[:：]\s*(不?通过)", content)
            if match:
                status = 'PASS' if match.group(1) == "通过" else 'FAIL'
                if status == 'FAIL':
                    # 提取失败原因（格式：原因：...）
                    reason_match = re.search(r"原因[：:].{0,200}", content)
                    if reason_match:
                        reason = reason_match.group(0)
                return status, reason
        except Exception:
            pass
    
    # 无法确定执行状态
    return 'UNKNOWN', '无法确定执行状态'


def _get_case_dir(plan_id: str, exec_index: int, plans_store: dict) -> Optional[Path]:
    """
    获取测试用例目录路径
    
    根据计划ID和执行索引，在任务目录中查找对应的用例目录。
    用例目录命名格式：{exec_index}_{case_name}，例如 "1_登录测试"
    
    Args:
        plan_id: 计划唯一标识符
        exec_index: 执行索引（从1开始）
        plans_store: 计划数据存储字典
    
    Returns:
        Path对象或None：找到返回用例目录路径，未找到返回None
    """
    task_dir = plans_store[plan_id].get("task_dir")
    if not task_dir:
        return None
    
    task_dir_path = Path(task_dir)
    if not task_dir_path.exists():
        return None
    
    # 遍历目录，根据前缀匹配执行索引
    for d in sorted(task_dir_path.iterdir()):
        if d.is_dir():
            prefix = d.name.split("_")[0]  # 提取目录名前缀（执行索引）
            if prefix.isdigit() and int(prefix) == exec_index:
                return d
    
    return None


def _find_agent_log(case_dir: Path) -> Optional[Path]:
    """
    查找agent.log文件
    
    在用例目录及其子目录中查找agent.log文件，优先选择文件大小最大的日志文件。
    
    Args:
        case_dir: 用例报告目录路径
    
    Returns:
        Path对象或None：找到返回日志文件路径，未找到返回None
    """
    log_files = list(case_dir.rglob("agent.log"))
    if not log_files:
        return None
    
    # 选择文件大小最大的日志文件（通常是主日志）
    best = max(log_files, key=lambda f: f.stat().st_size)
    if best.stat().st_size == 0:
        # 如果最大文件为空，选择其他非空文件
        others = [f for f in log_files if f != best and f.stat().st_size > 0]
        return others[0] if others else None
    
    return best


def _find_report_subdir(case_dir: Path) -> Optional[Path]:
    """
    查找报告子目录
    
    在用例目录中查找标准格式的报告子目录（日期时间格式）。
    
    目录结构示例：
    case_dir/
      2024-05-29/
        14-30-45/
          report.html
          agent.log
    
    Args:
        case_dir: 用例报告目录路径
    
    Returns:
        Path对象或None：找到返回报告子目录路径，未找到返回None
    """
    for d in case_dir.iterdir():
        if d.is_dir() and re.match(r"\d{4}-\d{2}-\d{2}$", d.name):
            for sub in d.iterdir():
                if sub.is_dir() and re.match(r"\d{2}-\d{2}-\d{2}$", sub.name):
                    return sub
    
    return None


def _find_all_report_subdirs(case_dir: Path) -> list[Path]:
    """
    查找所有报告子目录，按修改时间降序排列（最新的在前）

    Args:
        case_dir: 用例报告目录路径

    Returns:
        Path 列表，可能为空
    """
    results = []
    if not case_dir.exists():
        return results
    for d in case_dir.iterdir():
        if d.is_dir() and re.match(r"\d{4}-\d{2}-\d{2}$", d.name):
            for sub in d.iterdir():
                if sub.is_dir() and re.match(r"\d{2}-\d{2}-\d{2}$", sub.name):
                    results.append(sub)
    results.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return results


def _strip_bom(content: str) -> str:
    """去除文本开头的 BOM 标记"""
    if content.startswith("\ufeff"):
        return content[1:]
    return content


def load_annotations() -> dict:
    """
    加载所有用例的标注数据

    从共享的 case_annotations.json 文件读取，按 uuid 索引。

    Returns:
        dict: uuid(str) -> annotation dict
    """
    from constants import ANNOTATIONS_FILE
    if not ANNOTATIONS_FILE.exists():
        return {}
    try:
        with open(ANNOTATIONS_FILE, "r", encoding="utf-8") as f:
            content = f.read()
            content = _strip_bom(content)
            return json.loads(content)
    except Exception:
        return {}


_annotation_lock = asyncio.Lock()

async def save_annotation(case_uuid: str, annotation: dict) -> dict:
    """
    保存单条用例标注数据

    将标注写入共享的 case_annotations.json，按 uuid 索引。
    使用 asyncio.Lock 防止并发写入导致的竞态条件。
    采用原子写入（先写临时文件再重命名）确保数据完整性。

    Args:
        case_uuid: 用例唯一标识符
        annotation: 标注数据字典

    Returns:
        dict: 保存后的标注数据（含 annotated_at 时间戳）
    """
    from constants import ANNOTATIONS_FILE

    async with _annotation_lock:
        all_ann = load_annotations()
        annotation["annotated_at"] = datetime.now().isoformat()
        all_ann[case_uuid] = annotation

        ANNOTATIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = ANNOTATIONS_FILE.with_suffix(".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(all_ann, f, ensure_ascii=False, indent=2)
        tmp_path.replace(ANNOTATIONS_FILE)

        return annotation