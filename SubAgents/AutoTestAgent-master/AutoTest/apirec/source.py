"""Recording source constants."""

from enum import Enum


class RecordingSource(str, Enum):
    """Identifies the origin of an API call."""
    SINGLE_AGENT = "single_agent"
    TASK_SPLITTER = "task_splitter"
    SCRIPT_CONVERTOR = "script_convertor"
    DEBUG_SESSION = "debug_session"
    ANALYZE_SERVICE = "analyze_service"
    CASE_SERVICE = "case_service"
    LAYERED_DECISION = "layered_decision"
