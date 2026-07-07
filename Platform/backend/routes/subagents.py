from pathlib import Path
from typing import Optional, List, Dict, Any

from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/api/subagents", tags=["subagents"])

SUBAGENTS_DIR = Path(__file__).resolve().parent.parent.parent.parent / "SubAgents"


def _resolve_subagent_dir(subagent_name: str) -> Optional[Path]:
    direct = SUBAGENTS_DIR / subagent_name
    if direct.is_dir():
        return direct

    suffixed = SUBAGENTS_DIR / f"{subagent_name}-master"
    if suffixed.is_dir():
        return suffixed

    lowered = subagent_name.lower()
    for candidate in SUBAGENTS_DIR.iterdir() if SUBAGENTS_DIR.exists() else []:
        if candidate.is_dir() and candidate.name.lower() in {lowered, f"{lowered}-master"}:
            return candidate
    return None


@router.get("/{subagent_name}/files")
async def list_subagent_files(subagent_name: str):
    """List files in a subagent directory."""
    subagent_dir = _resolve_subagent_dir(subagent_name)
    if not subagent_dir:
        raise HTTPException(404, f"SubAgent {subagent_name} not found")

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
    subagent_dir = _resolve_subagent_dir(subagent_name)
    if not subagent_dir:
        raise HTTPException(404, f"SubAgent {subagent_name} not found")

    target = (subagent_dir / file_path).resolve()
    if not str(target).startswith(str(subagent_dir.resolve())):
        raise HTTPException(403, "Access denied")
    if not target.exists() or not target.is_file():
        raise HTTPException(404, f"File {file_path} not found")

    content = target.read_text(encoding="utf-8", errors="replace")
    return {"content": content, "path": file_path, "size": target.stat().st_size}
