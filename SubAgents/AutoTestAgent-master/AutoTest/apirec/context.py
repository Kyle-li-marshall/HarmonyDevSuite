"""Context variables for API recording."""

from contextvars import ContextVar
from typing import Optional

# ContextVar for async context propagation
current_step_number: ContextVar[Optional[int]] = ContextVar('current_step_number', default=None)

# Global fallback for cases where ContextVar doesn't propagate
_global_step_number: Optional[int] = None

def set_step_number(step: Optional[int]) -> None:
    """Set the current step number (both ContextVar and global)."""
    global _global_step_number
    current_step_number.set(step)
    _global_step_number = step

def get_step_number() -> Optional[int]:
    """Get the current step number (tries ContextVar first, then global)."""
    step = current_step_number.get()
    if step is not None:
        return step
    return _global_step_number

