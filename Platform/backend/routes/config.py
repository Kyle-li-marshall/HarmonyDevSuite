from __future__ import annotations

import asyncio
import shutil

from fastapi import APIRouter
from fastapi import HTTPException

from services.environment_config_service import (
    get_autotest_config,
    get_config_paths,
    get_runtime_config,
    mask_api_keys,
    mask_runtime_api_keys,
    merge_preserving_blank_api_keys,
    merge_preserving_blank_runtime_api_keys,
    save_autotest_config,
    save_runtime_config,
)
from utils.which import which

router = APIRouter(prefix="/api/config", tags=["config"])
HOMEGRAPH_MIN_VERSION = (1, 4, 0)


def _version_tuple(value: str) -> tuple[int, int, int]:
    match = __import__("re").search(r"(\d+)\.(\d+)\.(\d+)", value)
    return tuple(map(int, match.groups())) if match else (0, 0, 0)


@router.get("/homegraph")
async def get_homegraph_status():
    executable = shutil.which("homegraph")
    if not executable:
        return {"installed": False, "compatible": False, "version": None}

    try:
        process = await asyncio.create_subprocess_exec(
            executable,
            "--version",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=10)
    except (OSError, asyncio.TimeoutError) as exc:
        return {"installed": False, "compatible": False, "version": None, "detail": str(exc)}

    output = (stdout or stderr).decode(errors="replace").strip()
    version = output.splitlines()[0] if output else None
    installed = process.returncode == 0
    compatible = installed and _version_tuple(version or "") >= HOMEGRAPH_MIN_VERSION
    detail = None if installed else output
    if installed and not compatible:
        detail = "HomeGraph 版本过低，需要升级到 1.4.0 或更高版本"
    return {"installed": installed, "compatible": compatible, "version": version, "detail": detail}


@router.post("/homegraph/install")
async def install_homegraph():
    npm = shutil.which("npm")
    if not npm:
        raise HTTPException(status_code=400, detail="未找到 npm，请先安装 Node.js 22.5 或更高版本")

    try:
        process = await asyncio.create_subprocess_exec(
            npm,
            "install",
            "-g",
            "homegraph",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=300)
    except asyncio.TimeoutError as exc:
        raise HTTPException(status_code=504, detail="HomeGraph 安装超时，请稍后重试") from exc
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"HomeGraph 安装启动失败：{exc}") from exc

    output = (stderr or stdout).decode(errors="replace").strip()
    if process.returncode != 0:
        raise HTTPException(status_code=500, detail=output or "HomeGraph 安装失败")

    executable = shutil.which("homegraph")
    return {"installed": executable is not None, "compatible": executable is not None, "version": None, "detail": output or None}


@router.get("")
async def get_environment_config():
    return {
        "platform": mask_runtime_api_keys(get_runtime_config()),
        "autotest": mask_api_keys(get_autotest_config()),
        "paths": get_config_paths(),
    }


@router.put("")
async def update_environment_config(payload: dict):
    platform_config = payload.get("platform")
    autotest_config = payload.get("autotest")

    if isinstance(platform_config, dict):
        save_runtime_config(merge_preserving_blank_runtime_api_keys(platform_config))
    if isinstance(autotest_config, dict):
        save_autotest_config(merge_preserving_blank_api_keys(autotest_config))

    return {
        "platform": mask_runtime_api_keys(get_runtime_config()),
        "autotest": mask_api_keys(get_autotest_config()),
        "paths": get_config_paths(),
    }
