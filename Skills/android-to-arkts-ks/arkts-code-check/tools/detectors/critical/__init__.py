#!/usr/bin/env python3
"""Critical 检测器模块"""
from .rule_id import RuleID
from .type_system import TypeSystemDetector
from .destructuring import DestructuringDetector
from .language_features import LanguageFeaturesDetector
from .advanced_types import AdvancedTypesDetector
from .object_literals import ObjectLiteralsDetector
from .other_rules import OtherRulesDetector

__all__ = [
    'RuleID',
    'TypeSystemDetector',
    'DestructuringDetector',
    'LanguageFeaturesDetector',
    'AdvancedTypesDetector',
    'ObjectLiteralsDetector',
    'OtherRulesDetector',
]
