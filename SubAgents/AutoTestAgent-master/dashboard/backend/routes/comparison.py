"""
对比组相关路由

提供对比组的创建、查询、报告生成和删除等 API 接口。
"""

from typing import Optional
from fastapi import FastAPI, HTTPException

from logger import logger
from models.comparison_models import (
    ComparisonGroupRequest,
    ComparisonGroup,
)
from services.comparison_service import ComparisonService


def register_comparison_routes(app: FastAPI, comparison_service: ComparisonService):
    """
    注册对比组相关路由

    Args:
        app: FastAPI 应用实例
        comparison_service: 对比组服务实例
    """

    @app.post("/api/comparison-groups", response_model=ComparisonGroup)
    async def create_comparison_group(body: ComparisonGroupRequest):
        """创建对比组（N 个独立任务 + 1 条分组记录）"""
        logger.info(f"API: 创建对比组 - {body.group_name}")

        if len(body.variants) < 2:
            raise HTTPException(status_code=400, detail="至少需要 2 个变体")

        variant_names = [v.variant_name for v in body.variants]
        if len(variant_names) != len(set(variant_names)):
            raise HTTPException(status_code=400, detail="变体名称不能重复")

        if not body.cases:
            raise HTTPException(status_code=400, detail="请选择测试用例")

        return await comparison_service.create_comparison_group(body)

    @app.get("/api/comparison-groups")
    async def list_comparison_groups():
        """获取对比组列表（按创建时间倒序）"""
        logger.info("API: 获取对比组列表")
        return comparison_service.list_groups()

    @app.get("/api/comparison-groups/{group_id}")
    async def get_comparison_group(group_id: str):
        """获取对比组详情及派生状态"""
        logger.info(f"API: 获取对比组 {group_id}")

        group = comparison_service.get_group(group_id)
        if not group:
            raise HTTPException(status_code=404, detail="Comparison group not found")

        status = comparison_service.get_group_status(group_id)
        return {"group": group, "status": status}

    @app.get("/api/comparison-groups/{group_id}/report")
    async def get_comparison_report(group_id: str):
        """获取对比报告（汇总 + 用例级对比）"""
        logger.info(f"API: 获取对比报告 {group_id}")

        report = comparison_service.generate_comparison_report(group_id)
        if report is None:
            raise HTTPException(status_code=404, detail="Comparison group not found")

        return report

    @app.delete("/api/comparison-groups/{group_id}")
    async def delete_comparison_group(group_id: str, cascade: Optional[bool] = True):
        """删除对比组，cascade=true 时级联删除所有成员任务"""
        logger.info(f"API: 删除对比组 {group_id}, cascade={cascade}")

        try:
            return await comparison_service.delete_group(group_id, cascade=cascade)
        except ValueError as e:
            raise HTTPException(status_code=404, detail=str(e))

    logger.info("对比组路由已注册（5个端点）")
