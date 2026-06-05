"""
提示词管理路由

支持多个提示词的 CRUD 操作，每个分类可设置一个默认提示词。
"""

from typing import Literal, Optional
from fastapi import FastAPI, HTTPException

from logger import logger
from models.prompt_models import CreatePromptRequest, UpdatePromptRequest
from services.prompt_service import PromptService


def register_prompts_routes(app: FastAPI, prompt_service: PromptService):

    @app.get("/api/analysis-prompts")
    async def list_prompts(category: Optional[str] = None):
        logger.info(f"API: 查询提示词列表 - category={category}")
        prompts = prompt_service.list(category)
        return [p.model_dump() for p in prompts]

    @app.get("/api/analysis-prompts/default/{category}")
    async def get_default_prompt(category: Literal["case", "task", "execute"]):
        logger.info(f"API: 获取默认提示词 - category={category}")
        content = prompt_service.get_default_content(category)
        if content is None:
            raise HTTPException(status_code=404, detail=f"未找到 {category} 分类的默认提示词")
        return {"content": content}

    @app.get("/api/analysis-prompts/{prompt_id}")
    async def get_prompt(prompt_id: str):
        logger.info(f"API: 获取提示词 - id={prompt_id}")
        prompt = prompt_service.get(prompt_id)
        if not prompt:
            raise HTTPException(status_code=404, detail="提示词不存在")
        return prompt.model_dump()

    @app.post("/api/analysis-prompts")
    async def create_prompt(body: CreatePromptRequest):
        logger.info(f"API: 创建提示词 - name={body.name}, category={body.category}")
        prompt = prompt_service.create(body)
        return prompt.model_dump()

    @app.put("/api/analysis-prompts/{prompt_id}")
    async def update_prompt(prompt_id: str, body: UpdatePromptRequest):
        logger.info(f"API: 更新提示词 - id={prompt_id}")
        prompt = prompt_service.update(prompt_id, body)
        if not prompt:
            raise HTTPException(status_code=404, detail="提示词不存在")
        return prompt.model_dump()

    @app.delete("/api/analysis-prompts/{prompt_id}")
    async def delete_prompt(prompt_id: str):
        logger.info(f"API: 删除提示词 - id={prompt_id}")
        deleted = prompt_service.delete(prompt_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="提示词不存在")
        return {"deleted": True}

    @app.put("/api/analysis-prompts/{prompt_id}/set-default")
    async def set_default_prompt(prompt_id: str):
        logger.info(f"API: 设为默认提示词 - id={prompt_id}")
        prompt = prompt_service.set_default(prompt_id)
        if not prompt:
            raise HTTPException(status_code=404, detail="提示词不存在")
        return prompt.model_dump()

    logger.info("提示词管理路由已注册（7个端点）")
