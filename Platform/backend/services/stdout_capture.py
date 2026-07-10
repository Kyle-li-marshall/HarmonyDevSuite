from __future__ import annotations
from typing import Optional, List, Dict, Any
import asyncio
from datetime import datetime


class StdoutCapture:
    _active: Dict[str, asyncio.subprocess.Process] = {}

    async def stream(self, proc: asyncio.subprocess.Process, task_id: str, node_id: str, callback):
        self._active[f"{task_id}:{node_id}"] = proc
        try:
            while True:
                line_bytes = await proc.stdout.readline()
                if not line_bytes:
                    break
                line = line_bytes.decode("utf-8", errors="replace").rstrip()
                if line:
                    await callback(task_id, node_id, line)
        except asyncio.CancelledError:
            pass
        finally:
            key = f"{task_id}:{node_id}"
            if key in self._active:
                del self._active[key]

    def cancel(self, task_id: str, node_id: str):
        key = f"{task_id}:{node_id}"
        if key in self._active:
            self._active[key].terminate()