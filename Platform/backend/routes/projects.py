"""Project management routes — CRUD + composition analysis, backed by SQLite."""
from __future__ import annotations

import asyncio
import os
import time
from pathlib import Path
from typing import Optional
import sqlite3
import json
from pydantic import BaseModel
from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/api/projects", tags=["projects"])

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DB_PATH = DATA_DIR / "projects.db"
DATA_DIR.mkdir(parents=True, exist_ok=True)


def _get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def _init_db():
    conn = _get_db()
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
    # Add workspace_path column (空间站工作路径绑定)
    try:
        conn.execute("ALTER TABLE projects ADD COLUMN workspace_path TEXT DEFAULT ''")
    except Exception:
        pass
    conn.commit()
    conn.close()


_init_db()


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
    # workspace_path: default empty if null
    if not d.get("workspace_path"):
        d["workspace_path"] = ""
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
async def browse_dirs(path: str = ""):
    """Browse local directories for folder picker."""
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
    except PermissionError:
        raise HTTPException(status_code=403, detail=f"无权限访问: {path}")

    # Parent directory — if at drive root, set special marker to go back to drive list
    parent = str(p.parent) if p.parent != p else ""
    # On Windows, if path is a drive root (e.g. E:\), parent should indicate "go to drive list"
    if os.name == 'nt' and len(str(p)) <= 3 and str(p)[1] == ':':
        parent = "__root__"

    return {"current": str(p), "parent": parent, "items": items}


def _read_agent_config(scenario_dir: Path) -> list:
    """读取场景目录下各 Agent 的配置（skills 列表 + 配置文件内容）。"""
    agent_configs = []

    # Agent 目录和配置文件映射
    agent_map = [
        {"dir": ".opencode", "name": "opencode", "label": "OpenCode", "config_file": "opencode.json"},
        {"dir": ".jiuwen", "name": "jiuwenswarm", "label": "JiuWen", "config_file": "jiuwen.json"},
        {"dir": ".deveco", "name": "deveco_coder", "label": "DevEco", "config_file": "deveco-coder.json"},
        {"dir": ".deveco-coder", "name": "deveco_coder", "label": "DevEco", "config_file": "deveco-coder.json"},
    ]

    seen = set()
    for am in agent_map:
        if am["name"] in seen:
            continue
        agent_dir = scenario_dir / am["dir"]
        if not agent_dir.is_dir():
            continue
        seen.add(am["name"])

        # Scan skills
        skills = []
        skills_dir = agent_dir / "skills"
        if skills_dir.is_dir():
            try:
                for skill_entry in sorted(skills_dir.iterdir(), key=lambda x: x.name.lower()):
                    if skill_entry.is_dir() and not skill_entry.name.startswith("."):
                        # Try to read SKILL.md description
                        skill_md = skill_entry / "SKILL.md"
                        description = ""
                        if skill_md.exists():
                            try:
                                lines = skill_md.read_text(encoding="utf-8", errors="replace").splitlines()[:10]
                                for line in lines:
                                    stripped = line.strip()
                                    if stripped and not stripped.startswith("---") and not stripped.startswith("#"):
                                        description = stripped[:100]
                                        break
                            except Exception:
                                pass
                        skills.append({
                            "name": skill_entry.name,
                            "description": description,
                        })
            except Exception:
                pass

        # Read config file
        config_content = None
        config_path = agent_dir / am["config_file"]
        if config_path.exists():
            try:
                raw = config_path.read_text(encoding="utf-8")
                config_content = json.loads(raw)
            except Exception:
                try:
                    config_content = config_path.read_text(encoding="utf-8")
                except Exception:
                    pass

        agent_configs.append({
            "name": am["name"],
            "label": am["label"],
            "dir": am["dir"],
            "skills": skills,
            "config": config_content,
        })

    return agent_configs


@router.get("/{project_id}/workspace-station")
async def get_workspace_station(project_id: str):
    """获取工程绑定的项目空间站详情（从磁盘读取结构化数据）。

    workspace_path 是 Root 空间站根路径（如 D:\\harmony_suit_workspace），
    项目空间站目录 = workspace_path / project_name。
    扫描项目空间站目录下的场景子目录和任务子目录，组装层级数据。
    """
    conn = _get_db()
    row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="工程不存在")

    project = dict(row)
    ws_path = project.get("workspace_path", "")
    if not ws_path:
        raise HTTPException(status_code=400, detail="该工程未绑定空间站路径")

    project_name = project.get("name", "")
    project_dir = Path(ws_path) / project_name

    if not project_dir.exists():
        raise HTTPException(status_code=404, detail=f"项目空间站目录不存在: {project_dir}")

    # Read project.json if exists
    project_info = {}
    pj = project_dir / "project.json"
    if pj.exists():
        try:
            project_info = json.loads(pj.read_text(encoding="utf-8"))
        except Exception:
            pass

    # 加载场景中文名映射
    scenario_names = {}
    try:
        import yaml
        scenarios_cfg_path = Path(__file__).resolve().parent.parent / "config" / "scenarios.yaml"
        if scenarios_cfg_path.exists():
            with open(scenarios_cfg_path, "r", encoding="utf-8") as f:
                cfg = yaml.safe_load(f)
            for s in cfg.get("scenarios", []):
                sid = s.get("id")
                sname = s.get("name")
                if sid and sname:
                    scenario_names[sid] = sname
    except Exception:
        pass

    # Scan scenario directories
    scenarios = []
    try:
        entries = sorted(os.listdir(project_dir), key=lambda x: x.lower())
    except PermissionError:
        raise HTTPException(status_code=403, detail=f"无权限访问: {project_dir}")

    for entry in entries:
        scenario_dir = project_dir / entry
        if not scenario_dir.is_dir():
            continue
        if entry.startswith(".") or entry == "project.json":
            continue
        has_agent = any((scenario_dir / d).is_dir() for d in [".opencode", ".jiuwen", ".deveco", ".deveco-coder"])
        has_sessions = (scenario_dir / "sessions").is_dir()
        if not has_agent and not has_sessions:
            continue

        # Read agent configs (skills + config)
        agents = _read_agent_config(scenario_dir)

        # Scan task directories (task-xxx)
        tasks = []
        try:
            sub_entries = sorted(os.listdir(scenario_dir), key=lambda x: x.lower())
        except PermissionError:
            sub_entries = []

        for sub in sub_entries:
            task_dir = scenario_dir / sub
            if not task_dir.is_dir():
                continue
            if not sub.startswith("task-"):
                continue
            output_dir = task_dir / "output"

            try:
                task_ctime = int(task_dir.stat().st_ctime)
            except Exception:
                task_ctime = 0

            tasks.append({
                "id": sub,
                "name": sub,
                "workspace_path": str(task_dir),
                "output_path": str(output_dir) if output_dir.exists() else "",
                "created_at": task_ctime,
            })

        scenarios.append({
            "id": f"sw-{entry[:8]}",
            "scenario_id": entry,
            "scenario_name": scenario_names.get(entry, entry == "custom-orchestrate" and "自定义编排" or entry),
            "workspace_path": str(scenario_dir),
            "task_workspaces": tasks,
            "agents": agents,
        })

    return {
        "name": project_name,
        "workspace_path": ws_path,
        "project_dir": str(project_dir),
        "source_project_path": project_info.get("source_project_path", project.get("path", "")),
        "project_type": project_info.get("project_type", "other"),
        "scenario_workspaces": scenarios,
    }


class ProjectCreate(BaseModel):
    name: str
    path: str
    description: str = ""
    app_type: str = "HOS"
    project_category: str = "source"
    workspace_path: str = ""


class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    path: Optional[str] = None
    description: Optional[str] = None
    app_type: Optional[str] = None
    project_category: Optional[str] = None
    workspace_path: Optional[str] = None


@router.get("")
async def list_projects():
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
                    from main import pipeline_service as ps
                    task = ps.get_task(task_id)
                    if task:
                        task_valid = True
                        task_status_val = task.status.value if hasattr(task.status, 'value') else str(task.status)
                except Exception:
                    pass
            if not task_valid:
                # Task not found — the task_id is stale or server restarted without the task
                # Try reading the task's feature_tree.json output first
                func_tree = _load_task_feature_tree(d["path"], task_id) if task_id else None
                if func_tree is None:
                    func_tree = _generate_function_tree(d["path"], d.get("composition"))
                # 复制 feature_tree.json 和 feature_tree_en.json 到项目空间站
                _copy_feature_tree_to_project_ws(d["path"], task_id)
                d["function_tree"] = func_tree
                d["function_tree_status"] = "generated"
                d["updated_at"] = time.time()
                tree_status_updates.append((d["id"], "generated", json.dumps(func_tree, ensure_ascii=False)))
            elif task_status_val == "completed":
                # Task completed — read the task's feature_tree.json output first
                func_tree = _load_task_feature_tree(d["path"], task_id) if task_id else None
                if func_tree is None:
                    func_tree = _generate_function_tree(d["path"], d.get("composition"))
                # 复制 feature_tree.json 和 feature_tree_en.json 到项目空间站
                _copy_feature_tree_to_project_ws(d["path"], task_id)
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
                asyncio.create_task(_bg_reanalyze(d["id"], d["path"]))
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
async def create_project(req: ProjectCreate):
    if not Path(req.path).exists():
        raise HTTPException(status_code=400, detail=f"路径不存在: {req.path}")

    now = time.time()
    pid = _gen_id()

    # 先创建记录，composition 后台异步分析
    conn = _get_db()
    try:
        conn.execute(
            "INSERT INTO projects (id, name, path, description, app_type, project_category, workspace_path, composition, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)",
            (pid, req.name, req.path, req.description, req.app_type, req.project_category, req.workspace_path, now, now),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        raise HTTPException(status_code=400, detail="该工程路径已存在")
    conn.close()

    # 后台异步分析成分，不阻塞响应
    asyncio.create_task(_bg_reanalyze(pid, req.path))

    # 如果绑定了空间站路径，初始化项目空间站目录
    if req.workspace_path:
        try:
            from main import workspace_service as ws
            ws.create_project_workspace(
                workspace_path=req.workspace_path,
                project_name=req.name,
                source_project_path=req.path,
                project_type=("android" if req.app_type == "AOS" else "harmony" if req.app_type == "HOS" else "other"),
                project_id=pid,
            )
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning(f"初始化空间站失败: {e}")

    return {
        "id": pid,
        "name": req.name,
        "path": req.path,
        "description": req.description,
        "app_type": req.app_type,
        "project_category": req.project_category,
        "workspace_path": req.workspace_path,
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
    if req.workspace_path is not None:
        updates["workspace_path"] = req.workspace_path
        # 如果绑定了空间站路径，确保项目空间站存在
        if req.workspace_path:
            try:
                from main import workspace_service as ws
                ws.ensure_project_workspace(
                    workspace_path=req.workspace_path,
                    project_id=project_id,
                    project_name=req.name or row["name"],
                    source_project_path=req.path or row["path"],
                    project_type=("android" if (req.app_type or row["app_type"]) == "AOS" else "harmony" if (req.app_type or row["app_type"]) == "HOS" else "other"),
                )
            except Exception as e:
                import logging
                logging.getLogger(__name__).warning(f"确保空间站存在失败: {e}")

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
    project = _row_to_dict(row)
    # 如果绑定了空间站路径，清理空间站目录
    workspace_path = project.get("workspace_path", "")
    if workspace_path:
        try:
            from main import workspace_service as ws
            ws.delete_project_workspace(workspace_path, project["name"])
        except Exception:
            pass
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


def _find_scenario_dir_on_disk(project_path: str, scenario_id: str = "custom-orchestrate") -> Path | None:
    """从磁盘上查找场景空间站目录，不依赖内存 _roots。"""
    try:
        from main import workspace_service as ws
        result = ws.find_project_by_path(project_path)
        if result:
            root, pw = result
            scenario_dir = Path(root.root_path) / pw.name / scenario_id
            if scenario_dir.is_dir():
                return scenario_dir
    except Exception:
        pass
    return None


def _copy_feature_tree_to_project_ws(project_path: str, task_id: str | None) -> None:
    """把任务空间站中的 feature_tree.json 和 feature_tree_en.json 复制到项目空间站根目录。"""
    if not task_id:
        return
    try:
        scenario_dir = _find_scenario_dir_on_disk(project_path)
        if not scenario_dir:
            return
        node_output = scenario_dir / task_id / "output" / "feature-checklist-gen"
        if not node_output.is_dir():
            return
        # 项目空间站根目录 = scenario_dir 的上级（即 project_dir）
        project_dir = scenario_dir.parent
        for fname in ("feature_tree.json", "feature_tree_en.json"):
            src = node_output / fname
            if src.is_file():
                import shutil
                shutil.copy2(str(src), str(project_dir / fname))
    except Exception:
        pass


def _load_task_feature_tree(project_path: str, task_id: str | None) -> dict | None:
    """Read the feature_tree.json generated by a specific task from workspace station."""
    if not task_id:
        return None
    try:
        scenario_dir = _find_scenario_dir_on_disk(project_path)
        if scenario_dir:
            candidate = scenario_dir / task_id / "output" / "feature-checklist-gen" / "feature_tree.json"
            if candidate.is_file():
                with open(candidate, "r", encoding="utf-8") as f:
                    return json.load(f)
    except Exception:
        pass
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
async def generate_function_tree(project_id: str):
    """Create a custom task with a single '功能清单树生成' node, set status to generating."""
    conn = _get_db()
    row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="工程不存在")

    project = _row_to_dict(row)

    # Create a custom task with a single node
    try:
        from ..models.models import CustomTaskRequest, PipelineNode, Pipeline, CodingAgentType
    except ImportError:
        from models.models import CustomTaskRequest, PipelineNode, Pipeline, CodingAgentType

    node = PipelineNode(
        id="feature-checklist-gen",
        name="功能清单树生成",
        skill="feature-checklist-gen",
        description="扫描工程目录，生成功能清单树（模块、页面、组件、服务）",
    )

    # Create the custom task via the global PipelineService instance
    from main import pipeline_service as ps

    custom_req = CustomTaskRequest(
        android_project_path=project["path"],
        target_project_path=project["path"],
        nodes=[node],
    )
    task = ps.create_custom_task(custom_req)
    task.scenario_name = "功能清单树生成"
    ps._persist_task(task)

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
    import asyncio
    asyncio.create_task(ps.start_task(task_id))

    project["function_tree_status"] = "generating"
    project["function_tree_task_id"] = task_id
    project["updated_at"] = time.time()
    return project


@router.post("/{project_id}/generate-tree-sync")
async def generate_function_tree_sync(project_id: str):
    """Synchronous tree generation — used internally by task completion callback."""
    conn = _get_db()
    row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="工程不存在")

    project = _row_to_dict(row)
    task_id = project.get("function_tree_task_id")
    func_tree = _load_task_feature_tree(project["path"], task_id) if task_id else None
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
async def get_function_tree(project_id: str):
    """Get the function tree data for display."""
    conn = _get_db()
    row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="工程不存在")
    project = _row_to_dict(row)
    # Always try to read from the task's feature_tree.json first
    task_id = project.get("function_tree_task_id")
    func_tree = _load_task_feature_tree(project["path"], task_id) if task_id else None
    if func_tree is None:
        func_tree = project.get("function_tree")
    return {
        "function_tree": func_tree,
        "function_tree_status": project.get("function_tree_status", "pending"),
        "function_tree_task_id": project.get("function_tree_task_id"),
    }
