"""ArkTS Code Review 检测器模块"""
from .base import Severity, CodeIssue, ArkTSParser
from .critical_type import CriticalTypeDetector
from .critical_arkui import CriticalArkUIDetector
from .critical_concurrent import CriticalConcurrentDetector


class CriticalDetector:
    """Critical 级别检测器 - 编译阻断问题（代理类，聚合三个子检测器）"""

    def __init__(self, parser: ArkTSParser):
        self.parser = parser

    def detect_all(self):
        issues = []
        issues.extend(CriticalTypeDetector(self.parser).detect_all())
        issues.extend(CriticalArkUIDetector(self.parser).detect_all())
        issues.extend(CriticalConcurrentDetector(self.parser).detect_all())
        return issues


__all__ = [
    'Severity', 'CodeIssue', 'ArkTSParser',
    'CriticalDetector',
    'CriticalTypeDetector', 'CriticalArkUIDetector', 'CriticalConcurrentDetector',
]
