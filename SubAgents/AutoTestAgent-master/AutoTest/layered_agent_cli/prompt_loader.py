#!/usr/bin/env python3
"""
提示词加载器
从 Markdown 文件加载提示词，支持版本号切换

提示词文件格式：
    prompts/planner_v2.0.md
    prompts/planner_v1.0.md
    prompts/planner_v1.1-dy.md

使用方法：
    from .prompt_loader import load_prompt, get_available_versions
    
    # 加载默认版本
    prompt = load_prompt()
    
    # 加载指定版本
    prompt = load_prompt("v2.0")
    
    # 获取可用版本列表
    versions = get_available_versions()
"""
import os
import re
from pathlib import Path
from typing import Dict, List, Optional

PROMPT_DIR = Path(__file__).parent / "prompts"

DEFAULT_VERSION = "v2.0"

_version_cache: Dict[str, str] = {}


def parse_version_from_filename(filename: str) -> Optional[str]:
    """从文件名解析版本号"""
    match = re.match(r"planner_([v]?[\d.]+(?:-[a-zA-Z]+)?)\.md", filename)
    if match:
        version = match.group(1)
        if not version.startswith("v"):
            version = "v" + version
        return version
    return None


def get_available_versions() -> List[str]:
    """获取所有可用的提示词版本"""
    if not PROMPT_DIR.exists():
        return []
    
    versions = []
    for file in PROMPT_DIR.glob("planner_*.md"):
        version = parse_version_from_filename(file.name)
        if version:
            versions.append(version)
    
    return sorted(versions, reverse=True)


def get_prompt_path(version: str) -> Optional[Path]:
    """获取指定版本提示词的文件路径"""
    if not version.startswith("v"):
        version = "v" + version
    
    if not PROMPT_DIR.exists():
        return None
    
    for file in PROMPT_DIR.glob("planner_*.md"):
        file_version = parse_version_from_filename(file.name)
        if file_version == version:
            return file
    
    return None


def load_prompt(version: Optional[str] = None, keep_headers: bool = True) -> str:
    """
    加载提示词
    
    Args:
        version: 提示词版本号（如 "v2.0", "2.0", "v1.1-dy"）
                 如果不指定，使用 DEFAULT_VERSION
        keep_headers: 是否保留 Markdown 标题标记
                      True: 保留标题，结构更清晰（推荐）
                      False: 移除标题，更简洁
    
    Returns:
        提示词内容字符串
    """
    target_version = version or DEFAULT_VERSION
    if not target_version.startswith("v"):
        target_version = "v" + target_version
    
    cache_key = f"{target_version}_headers_{keep_headers}"
    if cache_key in _version_cache:
        return _version_cache[cache_key]
    
    prompt_path = get_prompt_path(target_version)
    if not prompt_path:
        available = get_available_versions()
        raise FileNotFoundError(
            f"提示词版本 '{target_version}' 不存在。可用版本: {available}"
        )
    
    with open(prompt_path, "r", encoding="utf-8") as f:
        content = f.read()
    
    prompt_text = extract_prompt_content(content, keep_headers)
    
    _version_cache[cache_key] = prompt_text
    
    return prompt_text


def extract_prompt_content(md_content: str, keep_headers: bool = False) -> str:
    """
    从 Markdown 内容中提取提示词文本
    
    Markdown 格式：
    - 第一行是标题 # 规划层提示词 v2.0
    - 后面是元信息（版本、日期、描述）
    - 从第一个 ## 或 --- 开始是实际提示词内容
    
    Args:
        md_content: Markdown 内容
        keep_headers: 是否保留 Markdown 标题标记（#、##、###）
                      True: 保留标题，结构更清晰
                      False: 移除标题，更简洁
    
    处理规则：
    - 移除元信息行（> 开头的行）
    - 移除代码块标记（```）
    - 根据 keep_headers 决定是否移除标题标记
    - 保持其他内容不变
    """
    lines = md_content.split("\n")
    
    result_lines = []
    skip_meta = True
    
    for line in lines:
        if skip_meta:
            if line.startswith("##") or line.strip() == "---":
                skip_meta = False
            if line.startswith(">") or line.startswith("# ") or not line.strip():
                continue
        
        if not skip_meta:
            cleaned_line = clean_markdown_line(line, keep_headers)
            result_lines.append(cleaned_line)
    
    return "\n".join(result_lines).strip()


def clean_markdown_line(line: str, keep_headers: bool = False) -> str:
    """清理单行的 Markdown 标记"""
    if line.startswith("```"):
        return ""
    
    if keep_headers:
        return line
    
    if line.startswith("### "):
        return line[4:]
    
    if line.startswith("## "):
        return line[3:]
    
    if line.startswith("# "):
        return line[2:]
    
    return line


def get_version_info(version: str) -> Dict[str, str]:
    """
    获取提示词版本信息
    
    Returns:
        包含 version, date, description 的字典
    """
    if not version.startswith("v"):
        version = "v" + version
    
    prompt_path = get_prompt_path(version)
    if not prompt_path:
        return {"version": version, "date": "", "description": "未找到"}
    
    with open(prompt_path, "r", encoding="utf-8") as f:
        content = f.read()
    
    info = {"version": version, "date": "", "description": ""}
    
    for line in content.split("\n"):
        if line.startswith("> 版本:"):
            info["version"] = line.split(":", 1)[1].strip()
        elif line.startswith("> 更新日期:"):
            info["date"] = line.split(":", 1)[1].strip()
        elif line.startswith("> 描述:"):
            info["description"] = line.split(":", 1)[1].strip()
    
    return info


def list_all_prompts() -> List[Dict[str, str]]:
    """列出所有提示词及其信息"""
    versions = get_available_versions()
    return [get_version_info(v) for v in versions]


PLANNER_INSTRUCTIONS = load_prompt(DEFAULT_VERSION, keep_headers=True)


if __name__ == "__main__":
    print("=" * 60)
    print("提示词加载器测试")
    print("=" * 60)
    
    print(f"\n提示词目录: {PROMPT_DIR}")
    print(f"默认版本: {DEFAULT_VERSION}")
    
    print(f"\n可用版本:")
    for version in get_available_versions():
        info = get_version_info(version)
        print(f"  - {info['version']}: {info['description']} ({info['date']})")
    
    print(f"\n当前加载的提示词长度: {len(PLANNER_INSTRUCTIONS)} 字符")
    
    print(f"\n提示词前200字符:")
    print(PLANNER_INSTRUCTIONS[:200] + "...")