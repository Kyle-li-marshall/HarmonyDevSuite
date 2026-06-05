"""
文件处理工具函数

提供文件名清理、路径处理等通用文件操作功能。
"""

import re
from constants import _INVALID_FILENAME_CHARS


def _sanitize_filename(name: str, max_length: int = 50) -> str:
    """
    清理文件名，替换无效字符并限制长度
    
    处理规则：
    1. 替换无效字符（/ \\ : * ? " < > |）为下划线
    2. 移除控制字符（换行、制表符等）
    3. 移除首尾的点和空格
    4. 合并连续下划线
    5. 截断超长名称
    
    Args:
        name: 原始文件名
        max_length: 最大长度限制，默认50字符
    
    Returns:
        清理后的文件名
    
    Example:
        >>> _sanitize_filename("test/case:1")
        "test_case_1"
        >>> _sanitize_filename("很长的任务名称" * 10)
        "很长的任务名称很长的任务名称很长的任务名称很长的任务名称很..."
    """
    if not name:
        return "unnamed"
    
    # 替换无效字符
    for ch in _INVALID_FILENAME_CHARS:
        name = name.replace(ch, '_')
    
    # 移除控制字符
    name = re.sub(r'[\x00-\x1f\x7f-\x9f]', '', name)
    
    # 移除首尾的点和空格
    name = name.strip('. ')
    
    # 合并连续下划线
    name = re.sub(r'_+', '_', name)
    
    # 截断超长名称
    if len(name) > max_length:
        name = name[:max_length].rstrip('_')
    
    return name or "unnamed"