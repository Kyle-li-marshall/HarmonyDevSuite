#!/usr/bin/env python3
"""
ArkTS Code Review - 核心分析引擎

功能：
1. 解析 ArkTS/TS 文件（使用正则表达式模式匹配）
2. 应用分级检测规则（Critical → Warning → Suggestion → Optimization）
3. 生成结构化发现列表
"""

import os
import re
import json
import sys
from pathlib import Path
from typing import List, Dict, Set, Tuple
from dataclasses import dataclass, asdict
from enum import Enum


class Severity(Enum):
    """问题严重性级别"""
    CRITICAL = "Critical"      # 编译阻断
    WARNING = "Warning"        # 运行时风险
    SUGGESTION = "Suggestion"  # 编码规范
    OPTIMIZATION = "Optimization"  # 性能优化


@dataclass
class CodeIssue:
    """代码问题"""
    id: str
    severity: str
    category: str
    title: str
    file_path: str
    line_number: int
    column_number: int
    code_snippet: str
    description: str
    fix_suggestion: str
    reference_doc: str


class ArkTSParser:
    """ArkTS 代码解析器"""

    def __init__(self, file_path: Path):
        self.file_path = file_path
        self.content = file_path.read_text(encoding='utf-8')
        self.lines = self.content.split('\n')
        self.in_block_comment = self._compute_block_comment_mask()
        self.code_lines = self._build_code_lines()

    def _compute_block_comment_mask(self) -> List[bool]:
        """标记每行是否完全处于块注释 /* */ 内"""
        mask = []
        in_comment = False
        for line in self.lines:
            if in_comment:
                mask.append(True)
                if '*/' in line:
                    in_comment = False
            else:
                # 检查本行是否开启块注释
                start = line.find('/*')
                end = line.find('*/')
                if start != -1 and (end == -1 or end < start):
                    # 块注释在本行开启但未关闭
                    in_comment = True
                mask.append(False)  # 本行起始位置不在块注释内（可能含注释片段）
        return mask

    def _strip_line(self, line: str) -> str:
        """剥除单行内的字符串字面量、行尾单行注释和内联块注释"""
        # 替换字符串内容为空占位（保留引号，防止破坏结构检测）
        result = re.sub(r'"[^"\\]*(?:\\.[^"\\]*)*"', '""', line)
        result = re.sub(r"'[^'\\]*(?:\\.[^'\\]*)*'", "''", result)
        result = re.sub(r'`[^`\\]*(?:\\.[^`\\]*)*`', '``', result)
        # 剥除内联块注释 /* ... */（单行内开闭）
        result = re.sub(r'/\*.*?\*/', '', result)
        # 剥除行尾单行注释
        result = re.sub(r'//.*$', '', result)
        return result

    def _build_code_lines(self) -> List[str]:
        """构建剥除注释和字符串后的代码行列表，供检测器使用"""
        result = []
        for i, line in enumerate(self.lines):
            if self.in_block_comment[i]:
                result.append('')
            else:
                result.append(self._strip_line(line))
        return result

    def get_line(self, line_number: int) -> str:
        """获取指定行"""
        if 0 <= line_number < len(self.lines):
            return self.lines[line_number]
        return ""

    def get_snippet(self, line_number: int, context: int = 3) -> str:
        """获取代码片段"""
        start = max(0, line_number - context)
        end = min(len(self.lines), line_number + context + 1)
        snippet_lines = []
        for i in range(start, end):
            prefix = "→ " if i == line_number else "  "
            snippet_lines.append(f"{i + 1:4d}{prefix}{self.lines[i]}")
        return "\n".join(snippet_lines)

