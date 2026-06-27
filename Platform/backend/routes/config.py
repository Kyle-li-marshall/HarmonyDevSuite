from __future__ import annotations

from fastapi import APIRouter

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

router = APIRouter(prefix="/api/config", tags=["config"])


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
