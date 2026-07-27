"""Small, scenario-agnostic filesystem primitives."""
from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any, Mapping


def atomic_write_text(
    path: Path,
    value: str,
    *,
    encoding: str = "utf-8",
) -> None:
    """Durably replace one file with text written in the same directory."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}.",
        suffix=".tmp",
        dir=str(destination.parent),
    )
    try:
        with os.fdopen(descriptor, "w", encoding=encoding) as stream:
            stream.write(value)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_name, destination)
        if os.name != "nt":
            directory_fd = os.open(destination.parent, os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
    except Exception:
        try:
            os.unlink(temporary_name)
        except OSError:
            pass
        raise


def atomic_write_json_object(
    path: Path,
    value: Mapping[str, Any],
    *,
    trailing_newline: bool = True,
) -> None:
    payload = json.dumps(dict(value), indent=2, ensure_ascii=False)
    if trailing_newline:
        payload += "\n"
    atomic_write_text(path, payload)


def read_jsonc_object(path: Path) -> dict[str, Any]:
    """Read a JSON/JSONC object without corrupting comment markers in strings."""
    text = Path(path).read_text(encoding="utf-8")
    result: list[str] = []
    index = 0
    in_string = False
    escaped = False
    while index < len(text):
        char = text[index]
        if escaped:
            result.append(char)
            escaped = False
            index += 1
            continue
        if in_string and char == "\\":
            result.append(char)
            escaped = True
            index += 1
            continue
        if char == '"':
            in_string = not in_string
            result.append(char)
            index += 1
            continue
        if not in_string and char == "/" and index + 1 < len(text):
            next_char = text[index + 1]
            if next_char == "/":
                index += 2
                while index < len(text) and text[index] != "\n":
                    index += 1
                continue
            if next_char == "*":
                end = text.find("*/", index + 2)
                if end < 0:
                    raise ValueError(f"unterminated block comment in {path}")
                index = end + 2
                continue
        result.append(char)
        index += 1
    value = json.loads(re.sub(r",\s*([}\]])", r"\1", "".join(result)))
    if not isinstance(value, dict):
        raise ValueError(f"configuration must be a JSON object: {path}")
    return value
