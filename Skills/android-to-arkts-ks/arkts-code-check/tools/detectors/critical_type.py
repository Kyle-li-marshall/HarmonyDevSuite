#!/usr/bin/env python3
"""Critical 级别检测器 - 主入口文件

该文件整合所有子检测器，提供统一的检测接口。
"""
from typing import List
from .base import ArkTSParser, CodeIssue
from .critical import (
    RuleID,
    TypeSystemDetector,
    DestructuringDetector,
    LanguageFeaturesDetector,
    AdvancedTypesDetector,
    ObjectLiteralsDetector,
    OtherRulesDetector,
)


class CriticalTypeDetector:
    """Critical 级别检测器 - 类型系统与语言约束

    整合所有子检测器，提供统一的检测接口。
    """

    def __init__(self, parser: ArkTSParser):
        self.parser = parser
        self.issues: List[CodeIssue] = []

        # 初始化所有子检测器
        self.detectors = [
            TypeSystemDetector(parser),
            DestructuringDetector(parser),
            LanguageFeaturesDetector(parser),
            AdvancedTypesDetector(parser),
            ObjectLiteralsDetector(parser),
            OtherRulesDetector(parser),
        ]

    def detect_all(self) -> List[CodeIssue]:
        """执行所有 CriticalTypeDetector 检测

        按顺序调用所有子检测器，并汇总结果。
        """
        for detector in self.detectors:
            self.issues.extend(detector.detect_all())
        return self.issues


# 为了向后兼容，导出 RuleID
__all__ = ['CriticalTypeDetector', 'RuleID']
