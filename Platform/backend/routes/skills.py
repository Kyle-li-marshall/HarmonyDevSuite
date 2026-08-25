from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from pathlib import Path
import asyncio
import io
import json as json_module
import logging
import threading
import yaml
import zipfile
import shutil

from application import get_skill_manager
from services.skill_manager import SkillManager, SkillPullError
from utils.safe_path import (
    PathEscapeError,
    ResolvedAsset,
    UnsafeAssetNameError,
    _validate_asset_name,
    resolve_asset,
    safe_join,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/skills", tags=["skills"])

SKILLS_DIR = Path(__file__).resolve().parent.parent.parent.parent / ".skills"
ROOT_CATEGORY = "__root__"


def _extract_skill_description(instructions: str) -> str:
    """Extract the full description from SKILL.md YAML frontmatter.

    Falls back to the first meaningful content line if no frontmatter or
    no ``description`` field is present.
    """
    lines = instructions.splitlines()
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                try:
                    frontmatter = yaml.safe_load("\n".join(lines[1:i]))
                    if isinstance(frontmatter, dict) and frontmatter.get("description"):
                        return str(frontmatter["description"])
                except Exception:
                    pass
                break
    for line in lines[:10]:
        stripped = line.strip()
        if stripped and not stripped.startswith("---") and not stripped.startswith("#"):
            return stripped
    return ""


def _resolve_skill_asset(category: str, skill_name: str) -> ResolvedAsset:
    """Resolve a skill directory using the safe path resolver.

    Raises UnsafeAssetNameError (400) or PathEscapeError (403) on bad input;
    never returns a path outside SKILLS_DIR.
    """
    if category == ROOT_CATEGORY:
        return resolve_asset(SKILLS_DIR, skill_name)
    return resolve_asset(SKILLS_DIR, category, skill_name)


def _resolve_skill_dir_or_404(category: str, skill_name: str) -> Path:
    """Resolve a skill directory Path, mapping missing-dir errors to 404."""
    try:
        return _resolve_skill_asset(category, skill_name).directory
    except UnsafeAssetNameError as exc:
        if "does not exist" in str(exc):
            raise HTTPException(404, f"Skill {category}/{skill_name} not found") from exc
        raise HTTPException(400, f"Invalid skill identifier: {exc}") from exc
    except PathEscapeError as exc:
        raise HTTPException(403, f"Path escape blocked: {exc}") from exc


@router.get("")
async def list_skills(
    skill_manager: SkillManager = Depends(get_skill_manager),
):
    """List the same immutable Skill catalog used by compilers and adapters."""
    categories: dict[str, dict] = {}
    skills_root = SKILLS_DIR.resolve()
    for loaded in skill_manager.loaded_skills():
        relative = loaded.path.resolve().relative_to(skills_root)
        category = ROOT_CATEGORY if len(relative.parts) == 1 else relative.parts[0]
        description = _extract_skill_description(loaded.instructions)
        category_entry = categories.setdefault(
            category,
            {
                "name": "Root" if category == ROOT_CATEGORY else category,
                "skills": [],
                "skill_count": 0,
            },
        )
        category_entry["skills"].append({
            "name": loaded.name,
            "description": description,
            "source": loaded.source,
            "has_skill_md": True,
            "has_workflow": (loaded.path / "workflow.md").exists(),
            "has_roles": (loaded.path / "roles").is_dir(),
        })
        category_entry["skill_count"] += 1
    return {"categories": categories}


class PullSkillRequest(BaseModel):
    platform: str
    name: str
    repository: str
    remote_id: str = ""
    subdir: str = ""
    force: bool = False


@router.post("/pull")
async def pull_skill(
    req: PullSkillRequest,
    skill_manager: SkillManager = Depends(get_skill_manager),
):
    """Pull a remote Skill from Matrix/ModelScope to the local .skills/ directory.

    Returns an SSE stream with progress updates::

        data: {"progress": 10, "message": "正在克隆仓库..."}

    The final event contains the result::

        data: {"progress": 100, "message": "拉取完成", "result": {...}}

    On error::

        data: {"error": "..."}
    """
    logger.info(
        "POST /api/skills/pull: platform=%s name=%s repository=%s",
        req.platform, req.name, req.repository,
    )
    loop = asyncio.get_event_loop()
    queue: asyncio.Queue = asyncio.Queue()
    RESULT_KEY = "__result__"
    ERROR_KEY = "__error__"

    def on_progress(pct: int, message: str) -> None:
        loop.call_soon_threadsafe(
            queue.put_nowait, (pct, message)
        )

    def run_pull() -> None:
        try:
            pulled = skill_manager.pull_skill(
                platform=req.platform,
                name=req.name,
                repository=req.repository,
                remote_id=req.remote_id,
                subdir=req.subdir,
                force=req.force,
                on_progress=on_progress,
            )
            loop.call_soon_threadsafe(
                queue.put_nowait,
                (100, "拉取完成", {"name": pulled.name, "source": pulled.source, "path": str(pulled.path)}),
            )
        except SkillPullError as exc:
            logger.error(
                "Pull failed for %s/%s from %s: %s",
                req.platform, req.name, req.repository, exc,
            )
            loop.call_soon_threadsafe(
                queue.put_nowait, (-1, str(exc))
            )
        except Exception as exc:  # pragma: no cover
            logger.exception("Unexpected error during skill pull")
            loop.call_soon_threadsafe(
                queue.put_nowait, (-1, f"Unexpected error: {exc}")
            )

    thread = threading.Thread(target=run_pull, daemon=True)
    thread.start()

    async def generate():
        while True:
            item = await queue.get()
            pct = item[0]
            msg = item[1]
            if pct == -1:
                yield f"data: {json_module.dumps({'error': msg})}\n\n"
                break
            if pct == 100 and len(item) > 2:
                result = item[2]
                logger.info(
                    "Pull completed: name=%s source=%s path=%s",
                    result["name"], result["source"], result["path"],
                )
                yield f"data: {json_module.dumps({'progress': 100, 'message': msg, 'result': result})}\n\n"
                break
            yield f"data: {json_module.dumps({'progress': pct, 'message': msg})}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/{category}/{skill_name}/files")
async def list_skill_files(category: str, skill_name: str):
    """List all files in a skill directory."""
    skill_dir = _resolve_skill_dir_or_404(category, skill_name)

    files = []
    for file_path in sorted(skill_dir.rglob("*")):
        if file_path.is_file() and not file_path.name.startswith("."):
            rel_path = str(file_path.relative_to(skill_dir)).replace("\\", "/")
            size = file_path.stat().st_size
            files.append({
                "path": rel_path,
                "name": file_path.name,
                "size": size,
                "is_editable": file_path.suffix.lower() in (
                    ".md", ".yaml", ".yml", ".json", ".txt", ".py", ".js", ".ts",
                    ".sh", ".bat", ".ps1", ".css", ".html", ".xml", ".toml",
                ),
            })
    return {"files": files, "skill_name": skill_name, "category": category}


@router.get("/{category}/{skill_name}/files/{file_path:path}")
async def read_skill_file(category: str, skill_name: str, file_path: str):
    """Read a skill file content."""
    asset = _resolve_skill_asset(category, skill_name)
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


class FileUpdateRequest(BaseModel):
    content: str


@router.put("/{category}/{skill_name}/files/{file_path:path}")
async def write_skill_file(
    category: str,
    skill_name: str,
    file_path: str,
    req: FileUpdateRequest,
    skill_manager: SkillManager = Depends(get_skill_manager),
):
    """Write/update a skill file content."""
    asset = _resolve_skill_asset(category, skill_name)
    try:
        target = safe_join(asset, file_path)
    except UnsafeAssetNameError as exc:
        raise HTTPException(400, f"Invalid file path: {exc}") from exc
    except PathEscapeError as exc:
        raise HTTPException(403, f"Path escape blocked: {exc}") from exc

    if not target.parent.exists():
        target.parent.mkdir(parents=True, exist_ok=True)

    target.write_text(req.content, encoding="utf-8")
    if target.name == "SKILL.md":
        skill_manager.load()
    return {"success": True, "path": file_path, "size": target.stat().st_size}


@router.get("/{category}/{skill_name}/download")
async def download_skill(category: str, skill_name: str):
    """Download a skill as a zip file."""
    skill_dir = _resolve_skill_dir_or_404(category, skill_name)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for file_path in skill_dir.rglob("*"):
            if file_path.is_file() and not file_path.name.startswith("."):
                arcname = str(file_path.relative_to(skill_dir)).replace("\\", "/")
                zf.write(file_path, arcname)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename={skill_name}.zip"},
    )


class SkillMetaUpdate(BaseModel):
    new_name: str | None = None
    new_category: str | None = None
    description: str | None = None


@router.put("/{category}/{skill_name}/meta")
async def update_skill_meta(
    category: str,
    skill_name: str,
    req: SkillMetaUpdate,
    skill_manager: SkillManager = Depends(get_skill_manager),
):
    """Update skill metadata: rename directory, move category, update SKILL.md description."""
    asset = _resolve_skill_asset(category, skill_name)
    skill_dir = asset.directory

    changes = []

    # 1. Update description in SKILL.md
    if req.description is not None:
        skill_md = skill_dir / "SKILL.md"
        if skill_md.exists():
            lines = skill_md.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True)
            # Find the first non-empty, non---, non-# line and replace it
            replaced = False
            for i, line in enumerate(lines):
                stripped = line.strip()
                if stripped and not stripped.startswith("---") and not stripped.startswith("#"):
                    lines[i] = req.description + "\n"
                    replaced = True
                    break
            if not replaced:
                # Prepend description after any frontmatter/title
                lines.insert(0, req.description + "\n")
            skill_md.write_text("".join(lines), encoding="utf-8")
            changes.append("description")

    # 2. Rename skill directory
    final_name = req.new_name if req.new_name else skill_name
    final_category = req.new_category if req.new_category else category

    if req.new_name and req.new_name != skill_name:
        existing = skill_manager.resolve(req.new_name)
        if existing is not None and existing.path != skill_dir:
            raise HTTPException(409, f"Skill name {req.new_name} already exists")
        try:
            _validate_asset_name(req.new_name)
        except UnsafeAssetNameError as exc:
            raise HTTPException(400, f"Invalid new_name: {exc}") from exc
        new_dir = skill_dir.parent / req.new_name
        if new_dir.exists():
            raise HTTPException(409, f"Target skill {req.new_name} already exists")
        skill_dir.rename(new_dir)
        skill_dir = new_dir
        changes.append("name")

    # 3. Move category
    if req.new_category and req.new_category != category:
        try:
            _validate_asset_name(req.new_category)
        except UnsafeAssetNameError as exc:
            raise HTTPException(400, f"Invalid new_category: {exc}") from exc
        target_cat_dir = SKILLS_DIR / req.new_category
        if not target_cat_dir.exists():
            target_cat_dir.mkdir(parents=True, exist_ok=True)
        new_dir = target_cat_dir / final_name
        if new_dir.exists() and new_dir != skill_dir:
            raise HTTPException(409, f"Target skill {req.new_category}/{final_name} already exists")
        if new_dir != skill_dir:
            shutil.move(str(skill_dir), str(new_dir))
            skill_dir = new_dir
        changes.append("category")

    skill_manager.load()
    return {
        "success": True,
        "changes": changes,
        "name": final_name,
        "category": final_category,
    }
