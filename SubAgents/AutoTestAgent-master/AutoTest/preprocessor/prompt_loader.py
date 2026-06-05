"""提示词加载器"""

import os
from pathlib import Path
from typing import Optional

PROMPT_DIR = Path(__file__).parent / "prompts"
DEFAULT_VERSION = "v1.0"
_prompt_cache: dict = {}


def load_splitter_prompt(version: Optional[str] = None) -> str:
    """加载任务拆分提示词"""
    target_version = version or DEFAULT_VERSION
    if not target_version.startswith("v"):
        target_version = "v" + target_version
    
    cache_key = f"task_splitter_{target_version}"
    if cache_key in _prompt_cache:
        return _prompt_cache[cache_key]
    
    prompt_file = PROMPT_DIR / f"task_splitter_{target_version}.md"
    if not prompt_file.exists():
        raise FileNotFoundError(f"提示词文件不存在: {prompt_file}")
    
    with open(prompt_file, "r", encoding="utf-8") as f:
        content = f.read()
    
    lines = content.split("\n")
    result_lines = []
    skip_meta = True
    
    for line in lines:
        if skip_meta:
            if line.startswith("## "):
                skip_meta = False
            if line.startswith(">") or line.startswith("# ") or not line.strip():
                continue
        
        if not skip_meta:
            result_lines.append(line)
    
    prompt_text = "\n".join(result_lines).strip()
    _prompt_cache[cache_key] = prompt_text
    
    return prompt_text


TASK_SPLITTER_PROMPT = load_splitter_prompt()