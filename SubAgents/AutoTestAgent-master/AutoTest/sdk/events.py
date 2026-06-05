import asyncio
import json
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional


class ProgressEventType(str, Enum):
    TASK_START = "task_start"
    THINKING = "thinking"
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"
    STEP_END = "step_end"
    TASK_COMPLETE = "task_complete"
    TASK_ERROR = "task_error"


@dataclass
class ProgressEvent:
    type: ProgressEventType
    step: int = 0
    data: dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)

    def to_json(self) -> str:
        return json.dumps({
            "type": self.type.value,
            "step": self.step,
            "data": self.data,
            "timestamp": self.timestamp,
        }, ensure_ascii=False)

    def to_sse(self) -> str:
        return f"data: {self.to_json()}\n\n"


class EventBus:
    def __init__(self):
        self._queue: asyncio.Queue[Optional[ProgressEvent]] = asyncio.Queue()
        self._closed = False

    async def emit(self, event: ProgressEvent) -> None:
        if not self._closed:
            await self._queue.put(event)

    def emit_nowait(self, event: ProgressEvent) -> None:
        if not self._closed:
            self._queue.put_nowait(event)

    async def close(self) -> None:
        self._closed = True
        await self._queue.put(None)

    def close_nowait(self) -> None:
        self._closed = True
        self._queue.put_nowait(None)

    def __aiter__(self) -> "EventBus":
        return self

    async def __anext__(self) -> ProgressEvent:
        event = await self._queue.get()
        if event is None:
            raise StopAsyncIteration
        return event
