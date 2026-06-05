"""路径工具类 - 自动查找项目根目录"""

from pathlib import Path
from datetime import datetime
from typing import Optional

PROJECT_ROOT_MARKERS = ['pyproject.toml']


def find_project_root(start_path: Optional[Path] = None) -> Path:
    """
    从当前路径向上查找项目根目录
    
    Args:
        start_path: 起始路径，默认为调用文件所在目录
    
    Returns:
        项目根目录的绝对路径
    
    Raises:
        RuntimeError: 未找到项目根目录
    
    Example:
        >>> find_project_root()
        Path("D:/Projects/AutoTestAgent")
    """
    if start_path is None:
        start_path = Path(__file__).resolve().parent
    
    current = start_path.resolve()
    
    for _ in range(10):
        for marker in PROJECT_ROOT_MARKERS:
            if (current / marker).exists():
                return current
        
        parent = current.parent
        if parent == current:
            break
        current = parent
    
    raise RuntimeError(f"未找到项目根目录，起始路径: {start_path}")


def get_report_base_dir() -> Path:
    """
    获取报告根目录
    
    Returns:
        报告根目录的绝对路径: {project_root}/reports
    
    Example:
        >>> get_report_base_dir()
        Path("D:/Projects/AutoTestAgent/reports")
    """
    project_root = find_project_root()
    return project_root / "reports"