import os
import re
from pathlib import Path
from typing import Dict, List, Optional

PROMPT_DIR = Path(__file__).parent / "prompts"
DEFAULT_VERSION = "v2.0"
_version_cache: Dict[str, str] = {}


def clear_cache():
    """清除提示词缓存"""
    _version_cache.clear()


def parse_version_from_filename(filename: str) -> Optional[str]:
    match = re.match(r"single_([v]?[\d.]+(?:-[a-zA-Z]+)?)\.md", filename)
    if match:
        version = match.group(1)
        if not version.startswith("v"):
            version = "v" + version
        return version
    return None


def get_available_versions() -> List[str]:
    if not PROMPT_DIR.exists():
        return []
    versions = []
    for file in PROMPT_DIR.glob("single_*.md"):
        version = parse_version_from_filename(file.name)
        if version:
            versions.append(version)
    return sorted(versions, reverse=True)


def get_prompt_path(version: str) -> Optional[Path]:
    if not version.startswith("v"):
        version = "v" + version
    if not PROMPT_DIR.exists():
        return None
    for file in PROMPT_DIR.glob("single_*.md"):
        file_version = parse_version_from_filename(file.name)
        if file_version == version:
            return file
    return None


def extract_prompt_content(md_content: str, keep_headers: bool = False) -> str:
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


def load_prompt(version: Optional[str] = None, keep_headers: bool = True) -> str:
    target_version = version or DEFAULT_VERSION
    if not target_version.startswith("v"):
        target_version = "v" + target_version
    
    cache_key = f"{target_version}_headers_{keep_headers}"
    if cache_key in _version_cache:
        return _version_cache[cache_key]
    
    prompt_path = get_prompt_path(target_version)
    if not prompt_path:
        available = get_available_versions()
        raise FileNotFoundError(f"版本 '{target_version}' 不存在。可用: {available}")
    
    with open(prompt_path, "r", encoding="utf-8") as f:
        content = f.read()
    
    prompt_text = extract_prompt_content(content, keep_headers)
    _version_cache[cache_key] = prompt_text
    return prompt_text


SINGLE_AGENT_PROMPT = load_prompt(DEFAULT_VERSION, keep_headers=True)