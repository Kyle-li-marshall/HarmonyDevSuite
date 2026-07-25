from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from pathlib import Path
import io
import zipfile
import shutil

from utils.safe_path import (
    PathEscapeError,
    ResolvedAsset,
    UnsafeAssetNameError,
    _validate_asset_name,
    resolve_asset,
    safe_join,
)

router = APIRouter(prefix="/api/skills", tags=["skills"])

SKILLS_DIR = Path(__file__).resolve().parent.parent.parent.parent / "Skills"
ROOT_CATEGORY = "__root__"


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
async def list_skills():
    """List all skill categories and their skills."""
    categories = {}
    if not SKILLS_DIR.exists():
        return {"categories": {}}

    root_skills = []
    for category_dir in sorted(SKILLS_DIR.iterdir()):
        if not category_dir.is_dir() or category_dir.name.startswith("."):
            continue
        if (category_dir / "SKILL.md").exists():
            skill_md = category_dir / "SKILL.md"
            description = ""
            lines = skill_md.read_text(encoding="utf-8", errors="replace").splitlines()[:10]
            for line in lines:
                stripped = line.strip()
                if stripped and not stripped.startswith("---") and not stripped.startswith("#"):
                    description = stripped[:100]
                    break
            root_skills.append({
                "name": category_dir.name,
                "description": description,
                "has_skill_md": True,
                "has_workflow": (category_dir / "workflow.md").exists(),
                "has_roles": (category_dir / "roles").is_dir(),
            })
            continue

        skills = []
        for skill_dir in sorted(category_dir.iterdir()):
            if not skill_dir.is_dir() or skill_dir.name.startswith("."):
                continue
            skill_md = skill_dir / "SKILL.md"
            description = ""
            if skill_md.exists():
                # Read first few lines for description
                lines = skill_md.read_text(encoding="utf-8").splitlines()[:10]
                for line in lines:
                    stripped = line.strip()
                    if stripped and not stripped.startswith("---") and not stripped.startswith("#"):
                        description = stripped[:100]
                        break
            skills.append({
                "name": skill_dir.name,
                "description": description,
                "has_skill_md": skill_md.exists(),
                "has_workflow": (skill_dir / "workflow.md").exists(),
                "has_roles": (skill_dir / "roles").is_dir(),
            })
        categories[category_dir.name] = {
            "name": category_dir.name,
            "skills": skills,
            "skill_count": len(skills),
        }

    if root_skills:
        categories[ROOT_CATEGORY] = {
            "name": "Root Skills",
            "skills": root_skills,
            "skill_count": len(root_skills),
        }
    return {"categories": categories}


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
async def write_skill_file(category: str, skill_name: str, file_path: str, req: FileUpdateRequest):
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
async def update_skill_meta(category: str, skill_name: str, req: SkillMetaUpdate):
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

    return {
        "success": True,
        "changes": changes,
        "name": final_name,
        "category": final_category,
    }
