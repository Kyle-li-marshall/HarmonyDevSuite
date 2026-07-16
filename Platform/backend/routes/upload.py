"""File upload endpoint for fidelity evaluation scenario."""
import os
import uuid
from pathlib import Path
from fastapi import APIRouter, UploadFile, File, HTTPException

router = APIRouter(prefix="/api/upload", tags=["upload"])

UPLOAD_DIR = Path(__file__).resolve().parent.parent / "data" / "uploads"


@router.post("/fidelity")
async def upload_fidelity_file(file: UploadFile = File(...)):
    """Upload a file for fidelity evaluation and return its absolute path."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

    # Use a unique prefix to avoid collisions
    safe_name = file.filename.replace("/", "_").replace("\\", "_")
    stored_name = f"{uuid.uuid4().hex[:8]}_{safe_name}"
    dest = UPLOAD_DIR / stored_name

    content = await file.read()
    dest.write_bytes(content)

    return {"path": str(dest.resolve()), "filename": file.filename, "size": len(content)}
