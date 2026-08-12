"""Project management routes — CRUD + composition analysis, backed by SQLite."""
from __future__ import annotations

import asyncio
import os
import time
from pathlib import Path
from typing import Optional
import sqlite3
import json
import threading
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException
from application import (
    get_pipeline_service,
    get_scenario_service,
    get_task_supervisor,
)
from models.models import TaskRequest
from services.scenario_service import ScenarioService
from services.homegraph_service import get_index_status, update_index
from services.pipeline_service import PipelineService
from utils.task_supervisor import TaskSupervisor

router = APIRouter(prefix="/api/projects", tags=["projects"])
HOMEGRAPH_PROJECT_TYPES = {"AOS", "HOS"}

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DB_PATH = DATA_DIR / "projects.db"
_DB_INITIALIZED = False
_DB_INIT_LOCK = threading.Lock()


def _connect_db() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def _init_db():
    global _DB_INITIALIZED
    conn = _connect_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS projects (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            path TEXT NOT NULL UNIQUE,
            description TEXT DEFAULT '',
            app_type TEXT DEFAULT 'HOS',
            composition TEXT,
            created_at REAL,
            updated_at REAL
        )
    """)
    # Add app_type column if it doesn't exist (migration)
    try:
        conn.execute("ALTER TABLE projects ADD COLUMN app_type TEXT DEFAULT 'HOS'")
    except Exception:
        pass
    # Add function_tree column if it doesn't exist (migration)
    try:
        conn.execute("ALTER TABLE projects ADD COLUMN function_tree TEXT")
    except Exception:
        pass
    # Add function_tree_status column (pending/generating/generated/failed)
    try:
        conn.execute("ALTER TABLE projects ADD COLUMN function_tree_status TEXT DEFAULT 'pending'")
    except Exception:
        pass
    # Add function_tree_task_id column to link the generation task
    try:
        conn.execute("ALTER TABLE projects ADD COLUMN function_tree_task_id TEXT")
    except Exception:
        pass
    # Add project_category column (source/transformed)
    try:
        conn.execute("ALTER TABLE projects ADD COLUMN project_category TEXT DEFAULT 'source'")
    except Exception:
        pass
    conn.commit()
    conn.close()
    _DB_INITIALIZED = True


def _get_db() -> sqlite3.Connection:
    if not _DB_INITIALIZED:
        with _DB_INIT_LOCK:
            if not _DB_INITIALIZED:
                _init_db()
    return _connect_db()


def _gen_id() -> str:
    return f"proj-{int(time.time() * 1000):x}"


def _row_to_dict(row: sqlite3.Row) -> dict:
    d = dict(row)
    if d.get("composition"):
        try:
            d["composition"] = json.loads(d["composition"])
        except Exception:
            d["composition"] = None
    else:
        d["composition"] = None
    # function_tree: null = not generated, non-null = generated
    if d.get("function_tree"):
        try:
            d["function_tree"] = json.loads(d["function_tree"])
        except Exception:
            d["function_tree"] = None
    else:
        d["function_tree"] = None
    # function_tree_status: default pending if null
    if not d.get("function_tree_status"):
        d["function_tree_status"] = "pending"
    # project_category: default source if null
    if not d.get("project_category"):
        d["project_category"] = "source"
    return d


def _analyze_composition(project_path: str) -> dict:
    """Analyze project composition: file type counts, framework, languages, key files."""
    p = Path(project_path)
    if not p.exists():
        return {"error": "path not found"}

    result: dict = {
        "file_counts": {},
        "line_counts": {},
        "total_files": 0,
        "total_lines": 0,
        "languages": [],
        "framework": "unknown",
        "key_files": [],
        "module_count": 0,
        "has_oh_framework": False,
        "has_gradle": False,
        "has_package_json": False,
    }

    key_files_map = {
        "build-profile.json5": "HarmonyOS build profile",
        "oh-package.json5": "HarmonyOS package",
        "build.gradle": "Gradle build",
        "settings.gradle": "Gradle settings",
        "package.json": "Node package",
        "AndroidManifest.xml": "Android manifest",
        "app.json5": "HarmonyOS app config",
        "hvigorfile.ts": "HarmonyOS hvigor",
    }

    ext_map = {
        ".ets": "ArkTS/ETS",
        ".ts": "TypeScript",
        ".js": "JavaScript",
        ".java": "Java",
        ".kt": "Kotlin",
        ".xml": "XML",
        ".json": "JSON",
        ".json5": "JSON5",
        ".css": "CSS",
        ".scss": "SCSS",
        ".html": "HTML",
        ".py": "Python",
        ".md": "Markdown",
    }

    skip_dirs = {"node_modules", ".git", ".idea", "build", "oh_modules", ".hvigor", ".cxx", "gradle"}

    # Extensions that are text/code files worth counting lines
    line_count_exts = {".ets", ".ts", ".js", ".java", ".kt", ".xml", ".json",
                       ".json5", ".css", ".scss", ".html", ".py", ".md"}

    for root, dirs, files in os.walk(p):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        for fn in files:
            result["total_files"] += 1
            ext = Path(fn).suffix.lower()
            if ext in ext_map:
                lang = ext_map[ext]
                result["file_counts"][lang] = result["file_counts"].get(lang, 0) + 1
                # Count lines for text files
                if ext in line_count_exts:
                    try:
                        fpath = os.path.join(root, fn)
                        with open(fpath, "r", encoding="utf-8", errors="replace") as f:
                            lines = sum(1 for _ in f)
                        result["line_counts"][lang] = result["line_counts"].get(lang, 0) + lines
                        result["total_lines"] += lines
                    except Exception:
                        pass
            if Path(root) == p and fn in key_files_map:
                result["key_files"].append({"file": fn, "desc": key_files_map[fn]})

    if any(kf["file"] in ("build-profile.json5", "oh-package.json5", "app.json5", "hvigorfile.ts") for kf in result["key_files"]):
        result["framework"] = "HarmonyOS"
        result["has_oh_framework"] = True
    elif any(kf["file"] in ("build.gradle", "settings.gradle") for kf in result["key_files"]):
        result["framework"] = "Android/Gradle"
        result["has_gradle"] = True
    elif any(kf["file"] == "package.json" for kf in result["key_files"]):
        result["framework"] = "Node.js"
        result["has_package_json"] = True

    module_count = 0
    for root, dirs, files in os.walk(p):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        if "build-profile.json5" in files or "build.gradle" in files:
            if Path(root) != p:
                module_count += 1
    result["module_count"] = module_count
    # Build languages list: [(lang, file_count, line_count), ...]
    result["languages"] = sorted(
        [(lang, cnt, result["line_counts"].get(lang, 0)) for lang, cnt in result["file_counts"].items()],
        key=lambda x: -x[1]
    )

    return result


async def _bg_reanalyze(pid: str, project_path: str):
    """后台异步分析成分并更新数据库"""
    try:
        composition = await asyncio.to_thread(_analyze_composition, project_path)
        conn = _get_db()
        conn.execute(
            "UPDATE projects SET composition = ?, updated_at = ? WHERE id = ?",
            (json.dumps(composition, ensure_ascii=False), time.time(), pid),
        )
        conn.commit()
        conn.close()
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning(f"后台成分分析失败 {pid}: {e}")


@router.get("/browse")
async def browse_dirs(path: str = "", include_files: bool = False):
    """Browse local directories (and optionally files) for picker."""
    if not path:
        # Return drive list on Windows
        import string
        drives = []
        if os.name == 'nt':
            for letter in string.ascii_uppercase:
                drive = f"{letter}:\\"
                if os.path.exists(drive):
                    drives.append({"name": f"{letter}:", "path": drive, "is_dir": True})
        else:
            drives = [{"name": "/", "path": "/", "is_dir": True}]
        return {"current": "", "items": drives}

    p = Path(path)
    if not p.exists():
        raise HTTPException(status_code=400, detail=f"路径不存在: {path}")

    items = []
    try:
        for entry in sorted(os.listdir(p), key=lambda x: (not os.path.isdir(os.path.join(p, x)), x.lower())):
            full = os.path.join(p, entry)
            if os.path.isdir(full):
                items.append({"name": entry, "path": full, "is_dir": True})
            elif include_files:
                items.append({"name": entry, "path": full, "is_dir": False})
    except PermissionError:
        raise HTTPException(status_code=403, detail=f"无权限访问: {path}")

    # Parent directory — if at drive root, set special marker to go back to drive list
    parent = str(p.parent) if p.parent != p else ""
    # On Windows, if path is a drive root (e.g. E:\), parent should indicate "go to drive list"
    if os.name == 'nt' and len(str(p)) <= 3 and str(p)[1] == ':':
        parent = "__root__"

    return {"current": str(p), "parent": parent, "items": items}


class ProjectCreate(BaseModel):
    name: str
    path: str
    description: str = ""
    app_type: str = "HOS"
    project_category: str = "source"


class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    path: Optional[str] = None
    description: Optional[str] = None
    app_type: Optional[str] = None
    project_category: Optional[str] = None


@router.get("")
async def list_projects(
    ps: PipelineService = Depends(get_pipeline_service),
):
    conn = _get_db()
    rows = conn.execute("SELECT * FROM projects ORDER BY created_at DESC").fetchall()
    conn.close()
    result = []
    needs_reanalyze = False
    tree_status_updates = []  # (project_id, new_status, function_tree_json_or_None)
    for r in rows:
        d = _row_to_dict(r)
        # Check if composition is stale (missing total_lines)
        if d.get("composition") and "total_lines" not in d["composition"]:
            needs_reanalyze = True
        # Validate generating status: check if the task actually exists
        if d.get("function_tree_status") == "generating":
            task_id = d.get("function_tree_task_id")
            task_valid = False
            task_status_val = None
            if task_id:
                try:
                    task = ps.get_task(task_id)
                    if task:
                        task_valid = True
                        task_status_val = task.status.value if hasattr(task.status, 'value') else str(task.status)
                except Exception:
                    pass
            if not task_valid:
                # Task not found — the task_id is stale or server restarted without the task
                # Try reading the task's feature_tree.json output first
                func_tree = _load_task_feature_tree(ps, task_id)
                if func_tree is None:
                    func_tree = _generate_function_tree(d["path"], d.get("composition"))
                # 复制 feature_tree.json 和 feature_tree_en.json 到项目空间站
                _copy_feature_tree_to_project_ws(ps, d["path"], task_id)
                d["function_tree"] = func_tree
                d["function_tree_status"] = "generated"
                d["updated_at"] = time.time()
                tree_status_updates.append((d["id"], "generated", json.dumps(func_tree, ensure_ascii=False)))
            elif task_status_val == "completed":
                # Task completed — read the task's feature_tree.json output first
                func_tree = _load_task_feature_tree(ps, task_id)
                if func_tree is None:
                    func_tree = _generate_function_tree(d["path"], d.get("composition"))
                # 复制 feature_tree.json 和 feature_tree_en.json 到项目空间站
                _copy_feature_tree_to_project_ws(ps, d["path"], task_id)
                d["function_tree"] = func_tree
                d["function_tree_status"] = "generated"
                d["updated_at"] = time.time()
                tree_status_updates.append((d["id"], "generated", json.dumps(func_tree, ensure_ascii=False)))
            elif task_status_val in ("failed", "cancelled"):
                d["function_tree_status"] = "failed"
                tree_status_updates.append((d["id"], "failed", None))
            # If task is created/running/paused, leave as generating (frontend will keep polling)
        result.append(d)
    # Auto-migrate stale compositions — fire background tasks, don't block
    if needs_reanalyze:
        for d in result:
            if d.get("composition") and "total_lines" not in d["composition"]:
                ps.task_supervisor.submit(
                    d["id"], lambda pid=d["id"], p=d["path"]: _bg_reanalyze(pid, p),
                    name="_bg_reanalyze", owner="project-analysis",
                )
    # Apply tree status updates
    if tree_status_updates:
        conn = _get_db()
        for pid, status, tree_json in tree_status_updates:
            if tree_json:
                conn.execute(
                    "UPDATE projects SET function_tree = ?, function_tree_status = ?, updated_at = ? WHERE id = ?",
                    (tree_json, status, time.time(), pid),
                )
            else:
                conn.execute(
                    "UPDATE projects SET function_tree_status = ?, updated_at = ? WHERE id = ?",
                    (status, time.time(), pid),
                )
        conn.commit()
        conn.close()
    return result


@router.post("")
async def create_project(
    req: ProjectCreate,
    ps: PipelineService = Depends(get_pipeline_service),
):
    if not Path(req.path).exists():
        raise HTTPException(status_code=400, detail=f"路径不存在: {req.path}")

    now = time.time()
    pid = _gen_id()

    # 先创建记录，composition 后台异步分析
    conn = _get_db()
    try:
        conn.execute(
            "INSERT INTO projects (id, name, path, description, app_type, project_category, composition, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, NULL, ?, ?)",
            (pid, req.name, req.path, req.description, req.app_type, req.project_category, now, now),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        raise HTTPException(status_code=400, detail="该工程路径已存在")
    conn.close()

    # 后台异步分析成分，不阻塞响应
    ps.task_supervisor.submit(
        pid, lambda: _bg_reanalyze(pid, req.path),
        name="_bg_reanalyze", owner="project-analysis",
    )

    return {
        "id": pid,
        "name": req.name,
        "path": req.path,
        "description": req.description,
        "app_type": req.app_type,
        "project_category": req.project_category,
        "composition": None,
        "created_at": now,
        "updated_at": now,
    }


@router.put("/{project_id}")
async def update_project(project_id: str, req: ProjectUpdate):
    conn = _get_db()
    row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="工程不存在")

    updates = {}
    if req.name is not None:
        updates["name"] = req.name
    if req.path is not None:
        if not Path(req.path).exists():
            conn.close()
            raise HTTPException(status_code=400, detail=f"路径不存在: {req.path}")
        updates["path"] = req.path
    if req.description is not None:
        updates["description"] = req.description
    if req.app_type is not None:
        updates["app_type"] = req.app_type
    if req.project_category is not None:
        updates["project_category"] = req.project_category

    updates["updated_at"] = time.time()

    set_clause = ", ".join(f"{k} = ?" for k in updates)
    values = list(updates.values()) + [project_id]
    conn.execute(f"UPDATE projects SET {set_clause} WHERE id = ?", values)
    conn.commit()

    row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    conn.close()
    return _row_to_dict(row)


@router.delete("/{project_id}")
async def delete_project(project_id: str):
    conn = _get_db()
    row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="工程不存在")
    cur = conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
    conn.commit()
    conn.close()
    return {"status": "ok"}


@router.post("/{project_id}/analyze")
async def analyze_project(project_id: str):
    conn = _get_db()
    row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="工程不存在")

    project = _row_to_dict(row)
    conn.close()

    composition = await asyncio.to_thread(_analyze_composition, project["path"])

    conn = _get_db()
    conn.execute(
        "UPDATE projects SET composition = ?, updated_at = ? WHERE id = ?",
        (json.dumps(composition, ensure_ascii=False), time.time(), project_id),
    )
    conn.commit()
    conn.close()

    project["composition"] = composition
    project["updated_at"] = time.time()
    return project


def _get_project_or_404(project_id: str) -> dict:
    conn = _get_db()
    row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="工程不存在")
    return _row_to_dict(row)


@router.get("/{project_id}/homegraph")
async def get_project_homegraph(
    project_id: str,
    supervisor: TaskSupervisor = Depends(get_task_supervisor),
):
    project = _get_project_or_404(project_id)
    if project.get("app_type") not in HOMEGRAPH_PROJECT_TYPES:
        raise HTTPException(
            status_code=400,
            detail="HomeGraph 索引仅适用于 Android 或 HarmonyOS 工程",
        )
    return await asyncio.to_thread(
        get_index_status,
        project["path"],
        supervisor=supervisor,
        task_id=f"homegraph-project-{project_id}",
    )


@router.post("/{project_id}/homegraph/index")
async def update_project_homegraph(
    project_id: str,
    supervisor: TaskSupervisor = Depends(get_task_supervisor),
):
    project = _get_project_or_404(project_id)
    if project.get("app_type") not in HOMEGRAPH_PROJECT_TYPES:
        raise HTTPException(
            status_code=400,
            detail="HomeGraph 索引仅适用于 Android 或 HarmonyOS 工程",
        )
    try:
        return await asyncio.to_thread(
            update_index,
            project["path"],
            supervisor=supervisor,
            task_id=f"homegraph-project-{project_id}",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


def _strip_json5_comments(text: str) -> str:
    """Remove // and /* */ comments from JSON5 text so it can be parsed by json.loads."""
    import re
    # Remove /* */ block comments
    text = re.sub(r'/\*.*?\*/', '', text, flags=re.DOTALL)
    # Remove // line comments (but not inside strings)
    result = []
    in_string = False
    escape = False
    i = 0
    while i < len(text):
        c = text[i]
        if escape:
            result.append(c)
            escape = False
            i += 1
            continue
        if c == '\\' and in_string:
            result.append(c)
            escape = True
            i += 1
            continue
        if c == '"':
            in_string = not in_string
            result.append(c)
            i += 1
            continue
        if not in_string and c == '/' and i + 1 < len(text) and text[i + 1] == '/':
            # Skip to end of line
            while i < len(text) and text[i] != '\n':
                i += 1
            continue
        result.append(c)
        i += 1
    return ''.join(result)


def _load_json5(filepath: str) -> dict | None:
    """Load a JSON5 file (strip comments and trailing commas)."""
    import re
    try:
        raw = Path(filepath).read_text(encoding='utf-8')
        cleaned = _strip_json5_comments(raw)
        # Remove trailing commas
        cleaned = re.sub(r',\s*([}\]])', r'\1', cleaned)
        return json.loads(cleaned)
    except Exception:
        return None


def _declared_task_output(
    ps: PipelineService,
    task_id: str | None,
    output_name: str,
) -> Path | None:
    if not task_id:
        return None
    task = ps.get_task(task_id)
    if task is None:
        return None
    task_dir = ps.task_repository.task_dir(task_id).resolve()
    for node in task.pipeline.nodes:
        spec = node.outputs.get(output_name)
        if not isinstance(spec, dict) or not spec.get("path"):
            continue
        candidate = (task_dir / str(spec["path"])).resolve()
        try:
            candidate.relative_to(task_dir)
        except ValueError:
            return None
        return candidate
    return None


def _copy_feature_tree_to_project_ws(
    ps: PipelineService,
    project_path: str,
    task_id: str | None,
) -> None:
    source = _declared_task_output(ps, task_id, "feature_tree")
    if source and source.is_file():
        import shutil

        shutil.copy2(source, Path(project_path) / "feature_tree.json")


def _load_task_feature_tree(
    ps: PipelineService,
    task_id: str | None,
) -> dict | None:
    candidate = _declared_task_output(ps, task_id, "feature_tree")
    if not candidate or not candidate.is_file():
        return None
    try:
        return json.loads(candidate.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _generate_function_tree(project_path: str, composition: dict | None = None) -> dict:
    """Generate a function tree by reading JSON config files in the project."""
    p = Path(project_path)
    if not p.exists():
        return {"error": "path not found"}

    if composition is None:
        composition = _analyze_composition(project_path)

    tree: dict = {
        "project_path": str(p),
        "project_name": p.name,
        "generated_at": time.time(),
        "modules": [],
        "summary": {
            "total_modules": 0,
            "total_pages": 0,
            "total_components": 0,
            "total_services": 0,
        },
    }

    skip_dirs = {"node_modules", ".git", ".idea", "build", "oh_modules", ".hvigor", ".cxx", "gradle",
                 "entrytypescript", "test_pipeline_outputs"}

    # Find the root build-profile.json5 (HarmonyOS) or build.gradle (Android)
    root_build_profile = None
    for filepath in [p / "build-profile.json5", p / "build.gradle"]:
        if filepath.exists():
            root_build_profile = filepath
            break

    modules = []

    # --- HarmonyOS: read build-profile.json5 → modules → module.json5 + oh-package.json5 ---
    if root_build_profile and root_build_profile.name == "build-profile.json5":
        bp = _load_json5(str(root_build_profile))
        if bp and "modules" in bp:
            for mod_def in bp["modules"]:
                mod_name = mod_def.get("name", "")
                mod_src = mod_def.get("srcPath", "./" + mod_name)
                mod_dir = (p / mod_src).resolve()
                if not mod_dir.exists():
                    continue

                module_info = {
                    "name": mod_name,
                    "path": str(mod_dir),
                    "type": "harmonyos",
                    "config_files": {},
                    "pages": [],
                    "components": [],
                    "services": [],
                }

                # Read module.json5
                module_json5_path = mod_dir / "src" / "main" / "module.json5"
                if module_json5_path.exists():
                    mod_data = _load_json5(str(module_json5_path))
                    if mod_data:
                        module_info["config_files"]["module.json5"] = {
                            "path": str(module_json5_path),
                            "data": mod_data,
                        }
                        # Read pages from main_pages.json
                        pages_ref = mod_data.get("module", {}).get("pages", "")
                        if pages_ref and pages_ref.startswith("$profile:"):
                            profile_name = pages_ref.split(":")[1]
                            main_pages_path = mod_dir / "src" / "main" / "resources" / "base" / "profile" / f"{profile_name}.json"
                            if main_pages_path.exists():
                                pages_data = _load_json5(str(main_pages_path))
                                if pages_data and "src" in pages_data:
                                    for src_path in pages_data["src"]:
                                        page_name = Path(src_path).stem
                                        ets_file = mod_dir / "src" / "main" / "ets" / f"{src_path}.ets"
                                        module_info["pages"].append({
                                            "name": page_name,
                                            "path": str(ets_file) if ets_file.exists() else src_path,
                                            "src": src_path,
                                        })

                        # Read abilities as components
                        mod_section = mod_data.get("module", {})
                        for ability in mod_section.get("abilities", []):
                            src_entry = ability.get("srcEntry", "")
                            if src_entry:
                                module_info["components"].append({
                                    "name": ability.get("name", Path(src_entry).stem),
                                    "path": str(mod_dir / "src" / "main" / src_entry.lstrip("./")),
                                    "type": "ability",
                                })
                        for ext_ability in mod_section.get("extensionAbilities", []):
                            src_entry = ext_ability.get("srcEntry", "")
                            if src_entry:
                                module_info["components"].append({
                                    "name": ext_ability.get("name", Path(src_entry).stem),
                                    "path": str(mod_dir / "src" / "main" / src_entry.lstrip("./")),
                                    "type": "extensionAbility",
                                })

                # Read oh-package.json5
                oh_pkg_path = mod_dir / "oh-package.json5"
                if oh_pkg_path.exists():
                    pkg_data = _load_json5(str(oh_pkg_path))
                    if pkg_data:
                        module_info["config_files"]["oh-package.json5"] = {
                            "path": str(oh_pkg_path),
                            "data": pkg_data,
                        }

                modules.append(module_info)
                tree["summary"]["total_modules"] += 1
                tree["summary"]["total_pages"] += len(module_info["pages"])
                tree["summary"]["total_components"] += len(module_info["components"])

    # --- Android: read build.gradle / settings.gradle ---
    elif root_build_profile and root_build_profile.name == "build.gradle":
        # Read settings.gradle for module list
        settings_path = p / "settings.gradle"
        if settings_path.exists():
            gradle_text = settings_path.read_text(encoding='utf-8')
            import re
            mod_matches = re.findall(r"['\"](:[^'\"]+)['\"]", gradle_text)
            for mod_gradle_path in mod_matches:
                mod_name = mod_gradle_path.strip(":").split("/")[-1]
                mod_dir = (p / mod_name).resolve()
                if not mod_dir.exists():
                    continue
                module_info = {
                    "name": mod_name,
                    "path": str(mod_dir),
                    "type": "android",
                    "config_files": {},
                    "pages": [],
                    "components": [],
                    "services": [],
                }
                # Read AndroidManifest.xml
                manifest_path = mod_dir / "src" / "main" / "AndroidManifest.xml"
                if manifest_path.exists():
                    module_info["config_files"]["AndroidManifest.xml"] = {"path": str(manifest_path)}
                    try:
                        import xml.etree.ElementTree as ET
                        tree_xml = ET.parse(str(manifest_path))
                        root_elem = tree_xml.getroot()
                        ns = {"android": "http://schemas.android.com/apk/res/android"}
                        for activity in root_elem.iter("activity"):
                            a_name = activity.get("{http://schemas.android.com/apk/res/android}name", "")
                            module_info["pages"].append({
                                "name": a_name.split(".")[-1],
                                "path": str(manifest_path),
                                "src": a_name,
                            })
                    except Exception:
                        pass
                modules.append(module_info)
                tree["summary"]["total_modules"] += 1
                tree["summary"]["total_pages"] += len(module_info["pages"])

    # Fallback: scan directories for build-profile.json5 if root not found
    if not modules:
        for root_dir, dirs, files in os.walk(p):
            dirs[:] = [d for d in dirs if d not in skip_dirs]
            if Path(root_dir) == p:
                continue
            if "build-profile.json5" in files:
                mod_name = Path(root_dir).name
                mod_dir = Path(root_dir)
                module_info = {
                    "name": mod_name,
                    "path": str(mod_dir),
                    "type": "harmonyos",
                    "config_files": {},
                    "pages": [],
                    "components": [],
                    "services": [],
                }
                # Read module.json5
                module_json5_path = mod_dir / "src" / "main" / "module.json5"
                if module_json5_path.exists():
                    mod_data = _load_json5(str(module_json5_path))
                    if mod_data:
                        module_info["config_files"]["module.json5"] = {
                            "path": str(module_json5_path),
                            "data": mod_data,
                        }
                        pages_ref = mod_data.get("module", {}).get("pages", "")
                        if pages_ref and pages_ref.startswith("$profile:"):
                            profile_name = pages_ref.split(":")[1]
                            main_pages_path = mod_dir / "src" / "main" / "resources" / "base" / "profile" / f"{profile_name}.json"
                            if main_pages_path.exists():
                                pages_data = _load_json5(str(main_pages_path))
                                if pages_data and "src" in pages_data:
                                    for src_path in pages_data["src"]:
                                        ets_file = mod_dir / "src" / "main" / "ets" / f"{src_path}.ets"
                                        module_info["pages"].append({
                                            "name": Path(src_path).stem,
                                            "path": str(ets_file) if ets_file.exists() else src_path,
                                            "src": src_path,
                                        })
                # Read oh-package.json5
                oh_pkg_path = mod_dir / "oh-package.json5"
                if oh_pkg_path.exists():
                    pkg_data = _load_json5(str(oh_pkg_path))
                    if pkg_data:
                        module_info["config_files"]["oh-package.json5"] = {
                            "path": str(oh_pkg_path),
                            "data": pkg_data,
                        }
                modules.append(module_info)
                tree["summary"]["total_modules"] += 1
                tree["summary"]["total_pages"] += len(module_info["pages"])

    tree["modules"] = modules
    tree["composition_ref"] = {
        "framework": composition.get("framework", "unknown"),
        "total_files": composition.get("total_files", 0),
        "languages": composition.get("languages", [])[:5],
    }
    return tree


@router.post("/{project_id}/generate-tree")
async def generate_function_tree(
    project_id: str,
    ps: PipelineService = Depends(get_pipeline_service),
    scenarios: ScenarioService = Depends(get_scenario_service),
):
    """Create the static test-design workflow restricted to its checklist node."""
    conn = _get_db()
    row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="工程不存在")

    project = _row_to_dict(row)

    request = TaskRequest(
        scenario_id="e2e-test-design",
        android_project_path=project["path"],
        target_project_path=project["path"],
        coding_agent_type="opencode",
        selected_nodes=["feature-checklist-gen"],
    )
    task = ps.create_task(request, scenarios)
    task.scenario_name = "功能清单树生成"
    ps.save_task(task)

    # Use the REAL task id returned by PipelineService
    task_id = task.id

    # Set status to generating and store the correct task_id
    conn.execute(
        "UPDATE projects SET function_tree_status = ?, function_tree_task_id = ?, updated_at = ? WHERE id = ?",
        ("generating", task_id, time.time(), project_id),
    )
    conn.commit()
    conn.close()

    # Auto-start the task
    ps.task_supervisor.submit(
        task_id, lambda: ps.start_task(task_id),
        name="start_task", owner="project-analysis",
    )

    project["function_tree_status"] = "generating"
    project["function_tree_task_id"] = task_id
    project["updated_at"] = time.time()
    return project


@router.post("/{project_id}/generate-tree-sync")
async def generate_function_tree_sync(
    project_id: str,
    ps: PipelineService = Depends(get_pipeline_service),
):
    """Synchronous tree generation — used internally by task completion callback."""
    conn = _get_db()
    row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="工程不存在")

    project = _row_to_dict(row)
    task_id = project.get("function_tree_task_id")
    func_tree = _load_task_feature_tree(ps, task_id)
    if func_tree is None:
        func_tree = _generate_function_tree(project["path"], project.get("composition"))

    conn.execute(
        "UPDATE projects SET function_tree = ?, function_tree_status = ?, updated_at = ? WHERE id = ?",
        (json.dumps(func_tree, ensure_ascii=False), "generated", time.time(), project_id),
    )
    conn.commit()
    conn.close()

    project["function_tree"] = func_tree
    project["function_tree_status"] = "generated"
    project["updated_at"] = time.time()
    return project


class FunctionTreeUpdate(BaseModel):
    function_tree: dict


@router.put("/{project_id}/function-tree")
async def update_function_tree(project_id: str, req: FunctionTreeUpdate):
    """Update the function tree content (manual edit)."""
    conn = _get_db()
    row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="工程不存在")

    conn.execute(
        "UPDATE projects SET function_tree = ?, function_tree_status = ?, updated_at = ? WHERE id = ?",
        (json.dumps(req.function_tree, ensure_ascii=False), "generated", time.time(), project_id),
    )
    conn.commit()
    conn.close()

    return _row_to_dict(row)


class FunctionTreeImport(BaseModel):
    """Import a function tree from JSON data."""
    function_tree: dict


@router.post("/{project_id}/import-tree")
async def import_function_tree(project_id: str, req: FunctionTreeImport):
    """Import a function tree from external JSON."""
    conn = _get_db()
    row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="工程不存在")

    conn.execute(
        "UPDATE projects SET function_tree = ?, function_tree_status = ?, updated_at = ? WHERE id = ?",
        (json.dumps(req.function_tree, ensure_ascii=False), "generated", time.time(), project_id),
    )
    conn.commit()
    conn.close()

    return _row_to_dict(row)


@router.get("/{project_id}/function-tree")
async def get_function_tree(
    project_id: str,
    ps: PipelineService = Depends(get_pipeline_service),
):
    """Get the function tree data for display."""
    conn = _get_db()
    row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="工程不存在")
    project = _row_to_dict(row)
    # Always try to read from the task's feature_tree.json first
    task_id = project.get("function_tree_task_id")
    func_tree = _load_task_feature_tree(ps, task_id)
    if func_tree is None:
        func_tree = project.get("function_tree")
    return {
        "function_tree": func_tree,
        "function_tree_status": project.get("function_tree_status", "pending"),
        "function_tree_task_id": project.get("function_tree_task_id"),
    }
