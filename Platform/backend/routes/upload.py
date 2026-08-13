"""File upload endpoint for fidelity evaluation scenario.

Closes SEC-03 / ASYNC-01: previously read the entire upload into memory
before writing. Now streams chunked writes through a `.part` temp file
and atomically renames on completion, with size + extension + MIME limits.
"""
from __future__ import annotations

import os
import uuid
from pathlib import Path

from fastapi import APIRouter, UploadFile, File, HTTPException

router = APIRouter(prefix="/api/upload", tags=["upload"])

UPLOAD_DIR = Path(__file__).resolve().parent.parent / "data" / "uploads"

# Streaming chunk size: 64 KiB balances syscall overhead and memory pressure.
_CHUNK_SIZE = 64 * 1024

# Per-file size limit: 100 MiB. Fidelity evaluation uploads are design
# screenshots and small JSON manifests; anything larger is suspicious.
_MAX_FILE_BYTES = 100 * 1024 * 1024

# Allowed extensions and MIME prefixes for fidelity uploads. The check is
# defence-in-depth — never trust the client-provided Content-Type alone.
_ALLOWED_EXTENSIONS = frozenset({
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp",
    ".json", ".txt", ".md", ".csv", ".log",
    ".htrace", ".ftrace", ".trace",
})
_ALLOWED_MIME_PREFIXES = (
    "image/",
    "application/json",
    "application/octet-stream",
    "text/plain",
    "text/markdown",
    "text/csv",
)


def _validate_extension(filename: str) -> str:
    if not filename:
        raise HTTPException(status_code=400, detail="No filename provided")
    safe_name = filename.replace("/", "_").replace("\\", "_")
    ext = Path(safe_name).suffix.lower()
    if ext not in _ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"File extension {ext!r} not allowed. Allowed: {sorted(_ALLOWED_EXTENSIONS)}",
        )
    return safe_name


def _validate_mime(content_type: str | None) -> None:
    if not content_type:
        # No Content-Type header is suspicious for an upload; reject.
        raise HTTPException(status_code=400, detail="Missing Content-Type")
    ct = content_type.split(";")[0].strip().lower()
    if not any(ct.startswith(prefix) for prefix in _ALLOWED_MIME_PREFIXES):
        raise HTTPException(
            status_code=415,
            detail=f"Content-Type {content_type!r} not allowed",
        )


@router.post("/fidelity")
async def upload_fidelity_file(file: UploadFile = File(...)):
    """Upload a file for fidelity evaluation and return its absolute path."""
    safe_name = _validate_extension(file.filename or "")
    _validate_mime(file.content_type)

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex[:8]}_{safe_name}"
    dest = UPLOAD_DIR / stored_name
    part_path = dest.with_suffix(dest.suffix + ".part")

    total = 0
    try:
        with open(part_path, "wb") as f:
            while True:
                chunk = await file.read(_CHUNK_SIZE)
                if not chunk:
                    break
                total += len(chunk)
                if total > _MAX_FILE_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail=f"File exceeds {_MAX_FILE_BYTES} byte limit",
                    )
                f.write(chunk)
                f.flush()
                os.fsync(f.fileno())
        os.replace(part_path, str(dest))
    except HTTPException:
        part_path.unlink(missing_ok=True)
        raise
    except OSError as exc:
        part_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"Upload failed: {exc}") from exc

    return {"path": str(dest.resolve()), "filename": file.filename, "size": total}
