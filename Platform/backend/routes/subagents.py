from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException

from utils.safe_path import (
    PathEscapeError,
    ResolvedAsset,
    UnsafeAssetNameError,
    find_asset_with_suffix,
    safe_join,
)

router = APIRouter(prefix="/api/subagents", tags=["subagents"])

SUBAGENTS_DIR = Path(__file__).resolve().parent.parent.parent.parent / "SubAgents"


def _resolve_subagent_asset(subagent_name: str) -> Optional[ResolvedAsset]:
    """Resolve a subagent directory, returning None if not found.

    Delegates to `safe_path.find_asset_with_suffix` so `..`, separators,
    absolute paths, and sibling-prefix attacks are rejected by the safe path
    resolver before any directory is read.
    """
    return find_asset_with_suffix(SUBAGENTS_DIR, subagent_name, suffix="-master")


@router.get("/{subagent_name}/files")
async def list_subagent_files(subagent_name: str):
    """List files in a subagent directory."""
    asset = _resolve_subagent_asset(subagent_name)
    if not asset:
        raise HTTPException(404, f"SubAgent {subagent_name} not found")

    subagent_dir = asset.directory
    files = []
    for file_path in sorted(subagent_dir.rglob("*")):
        if file_path.is_file() and not any(part.startswith(".") for part in file_path.relative_to(subagent_dir).parts):
            rel_path = str(file_path.relative_to(subagent_dir)).replace("\\", "/")
            files.append({
                "path": rel_path,
                "name": file_path.name,
                "size": file_path.stat().st_size,
                "is_editable": file_path.suffix.lower() in (
                    ".md", ".yaml", ".yml", ".json", ".txt", ".py", ".js", ".ts",
                    ".sh", ".bat", ".ps1", ".css", ".html", ".xml", ".toml",
                ),
            })
    return {"files": files, "subagent_name": subagent_name, "directory": subagent_dir.name}


@router.get("/{subagent_name}/files/{file_path:path}")
async def read_subagent_file(subagent_name: str, file_path: str):
    """Read a subagent file."""
    asset = _resolve_subagent_asset(subagent_name)
    if not asset:
        raise HTTPException(404, f"SubAgent {subagent_name} not found")

    try:
        target = safe_join(asset, file_path)
    except UnsafeAssetNameError as exc:
        raise HTTPException(400, f"Invalid file path: {exc}") from exc
    except PathEscapeError as exc:
        raise HTTPException(403, f"Path escape blocked: {exc}") from exc

    if not target.exists() or not target.is_file():
        raise HTTPException(404, f"File {file_path} not found")

    content = target.read_text(encoding="utf-8", errors="replace")
    return {"content": content, "path": file_path, "size": target.stat().st_size}
