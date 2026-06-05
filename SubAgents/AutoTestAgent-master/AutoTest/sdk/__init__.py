"""
AutoTest SDK - 稳定接口层

提供程序化 API 供外部调用（如 dashboard），隔离内部实现细节。
"""

from .events import EventBus, ProgressEvent, ProgressEventType

__all__ = [
    "EventBus",
    "ProgressEvent",
    "ProgressEventType",
]
