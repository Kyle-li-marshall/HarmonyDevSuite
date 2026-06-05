"""
资源管理路由

提供测试计划资源管理相关的 API 接口，包括：
- 创建、查询、更新、删除资源文件
- 统计资源执行状态和历史数据
"""

import json
import re
import uuid
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, HTTPException

from logger import logger
from constants import RESOURCES_PLANS_DIR
from models.resource_models import PlanResourceUpdateRequest
from models.pagination import PaginatedResponse
from utils.report_utils import _strip_bom


def _ensure_case_uuids(cases: list) -> bool:
    """
    确保用例列表中的每个用例都有 uuid，返回是否有修改。
    """
    modified = False
    for c in cases:
        if isinstance(c, dict) and not c.get("uuid"):
            c["uuid"] = str(uuid.uuid4())
            modified = True
    return modified


def register_resources_routes(app: FastAPI, plans_store: dict, task_service=None):
    """
    注册资源管理相关路由
    
    Args:
        app: FastAPI 应用实例
        plans_store: 计划数据存储字典
        task_service: 任务服务实例（用于获取执行统计）
    """
    
    def _get_plan_execution_stats(category: str) -> dict:
        """
        获取计划执行统计数据
        
        统计指定类别的测试计划执行情况，通过 task_service 查询任务执行结果。
        
        Args:
            category: str - 测试类别名称
        
        Returns:
            dict: 包含执行统计数据的字典
        """
        logger.info(f"获取计划执行统计 - 类别：{category}")
        
        stats = {
            "last_run_status": None,
            "last_run_time": None,
            "total_runs": 0,
            "pass_rate": 0,
            "avg_duration": 0,
        }
        
        if task_service is None:
            return stats
        
        runs = []
        
        # 遍历所有任务，筛选引用了该类别计划的任务
        for task_id, task_data in task_service.tasks_store.items():
            source_plans = task_data.get("source_plans") or []
            
            # 检查该任务是否引用了该类别的计划
            matched = False
            for plan_id in source_plans:
                plan = plans_store.get(plan_id)
                if plan and plan.get("category") == category:
                    matched = True
                    break
            
            if not matched:
                continue
            
            results = task_service.read_task_results(task_data)
            for item in results:
                runs.append({
                    "status": item.get("status", "UNKNOWN"),
                    "duration_seconds": item.get("duration_seconds", 0),
                    "start_time": item.get("start_time", ""),
                })
        
        if not runs:
            logger.info(f"无执行记录 - 类别：{category}")
            return stats
        
        # 计算统计数据
        stats["total_runs"] = len(runs)
        pass_count = sum(1 for r in runs if r.get("status") == "PASS")
        stats["pass_rate"] = round(pass_count / len(runs) * 100, 1)
        
        # 计算平均执行时长
        durations = [r["duration_seconds"] for r in runs if r.get("duration_seconds") and r["duration_seconds"] > 0]
        if durations:
            stats["avg_duration"] = round(sum(durations) / len(durations), 1)
        
        # 获取最后执行状态和时间
        sorted_runs = sorted(runs, key=lambda r: r.get("start_time", ""), reverse=True)
        if sorted_runs:
            stats["last_run_status"] = sorted_runs[0].get("status")
            stats["last_run_time"] = sorted_runs[0].get("start_time")
        
        logger.info(f"执行统计完成 - 类别：{category}，总执行：{stats['total_runs']}，通过率：{stats['pass_rate']}%")
        return stats
    
    @app.post("/api/plans/resources")
    async def create_plan_resource(body: dict):
        """
        创建资源计划
        
        创建新的测试计划资源文件，保存测试用例集合。
        
        Args:
            body: dict - 包含 category（类别名称）和 cases（用例列表）
        
        Returns:
            dict: 包含创建结果的文件名、类别、用例总数、bundle列表
        
        Raises:
            HTTPException: 400 - category 未提供
            HTTPException: 409 - 同名资源文件已存在
        
        Example:
            POST /api/plans/resources
            {
                "category": "登录测试",
                "cases": [
                    {
                        "case_name": "用户登录",
                        "test_steps": "打开应用，点击登录按钮",
                        "bundle_name": "com.example.app"
                    }
                ]
            }
        """
        logger.info("API: 创建资源计划")
        
        category = body.get("category", "")
        cases = body.get("cases", [])
        
        if not category:
            logger.warning("API: category 未提供")
            raise HTTPException(status_code=400, detail="category is required")
        
        safe_category = re.sub(r'[^\w\u4e00-\u9fff\-]', '_', category)
        filename = safe_category + ".json"
        file_path = RESOURCES_PLANS_DIR / filename
        
        if file_path.exists():
            logger.warning(f"API: 资源文件已存在 - {filename}")
            raise HTTPException(status_code=409, detail="Plan resource already exists")
        
        # 确保每个用例有 uuid
        if isinstance(cases, list):
            _ensure_case_uuids(cases)
        
        # 保存用例数据
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(cases, f, ensure_ascii=False, indent=2)
        
        logger.info(f"API: 资源文件已创建 - {filename}，用例数：{len(cases)}")
        
        # 统计bundle列表
        bundles = set()
        for c in cases:
            if isinstance(c, dict) and c.get("bundle_name"):
                bundles.add(c["bundle_name"])
        
        return {
            "filename": filename,
            "category": category,
            "total_cases": len(cases),
            "bundles": list(bundles)
        }
    
    @app.get("/api/plans/resources")
    async def list_plan_resources(
        page: Optional[int] = None,
        page_size: Optional[int] = None,
    ):
        """
        获取资源计划列表

        支持分页，不传分页参数时返回全量列表（向后兼容）。
        """
        logger.info("API: 获取资源计划列表")

        resources = []

        for json_file in sorted(RESOURCES_PLANS_DIR.glob("*.json")):
            try:
                with open(json_file, "r", encoding="utf-8") as f:
                    content = f.read()
                    content = _strip_bom(content)
                    cases = json.loads(content)

                    total = len(cases) if isinstance(cases, list) else 0
                    bundles = set()

                    if isinstance(cases, list):
                        for c in cases:
                            if c.get("bundle_name"):
                                bundles.add(c["bundle_name"])

                    category = json_file.stem
                    exec_stats = _get_plan_execution_stats(category)

                    resources.append({
                        "filename": json_file.name,
                        "category": category,
                        "total_cases": total,
                        "bundles": list(bundles),
                        "last_run_status": exec_stats.get("last_run_status"),
                        "last_run_time": exec_stats.get("last_run_time"),
                        "total_runs": exec_stats.get("total_runs", 0),
                        "pass_rate": exec_stats.get("pass_rate", 0),
                        "avg_duration": exec_stats.get("avg_duration", 0),
                    })
            except Exception as e:
                logger.warning(f"API: 加载资源文件失败 - {json_file}: {e}")
                continue

        logger.info(f"API: 返回 {len(resources)} 个资源计划")

        # 无分页参数时返回全量列表（向后兼容）
        if page is None or page_size is None:
            return resources

        total_count = len(resources)
        page = max(1, page)
        page_size = max(1, min(page_size, 100))
        start = (page - 1) * page_size
        items = resources[start:start + page_size]

        return PaginatedResponse(items=items, total=total_count, page=page, page_size=page_size)
    
    @app.get("/api/plans/resources/{filename}")
    async def get_plan_resource(filename: str):
        """
        获取单个资源文件
        
        返回指定资源文件的完整内容。
        
        Args:
            filename: str - 资源文件名（包含.json扩展名）
        
        Returns:
            dict: 包含文件名、类别、用例列表、总数
        
        Raises:
            HTTPException: 404 - 文件不存在
        
        Example:
            GET /api/plans/resources/login.json
        """
        logger.info(f"API: 获取单个资源文件 - {filename}")
        
        # 防止路径穿越：验证文件路径在合法目录内
        safe_filename = re.sub(r'[^\w\u4e00-\u9fff\-]', '_', filename.replace('.json', '')) + '.json'
        file_path = (RESOURCES_PLANS_DIR / safe_filename).resolve()
        if not str(file_path).startswith(str(RESOURCES_PLANS_DIR.resolve())):
            logger.warning(f"API: 资源文件路径不合法 - {filename}")
            raise HTTPException(status_code=403, detail="Invalid filename")
        
        if not file_path.exists() or not file_path.is_file():
            logger.warning(f"API: 资源文件不存在 - {filename}")
            raise HTTPException(status_code=404, detail="Plan resource not found")
        
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()
            content = _strip_bom(content)
            cases = json.loads(content)
        
        logger.info(f"API: 返回资源文件 - {filename}，用例数：{len(cases) if isinstance(cases, list) else 0}")
        
        return {
            "filename": filename,
            "category": file_path.stem,
            "cases": cases,
            "total_cases": len(cases) if isinstance(cases, list) else 0
        }
    
    @app.delete("/api/plans/resources/{filename}")
    async def delete_plan_resource(filename: str):
        """
        删除资源文件
        
        删除指定的资源计划文件。
        
        Args:
            filename: str - 资源文件名（包含.json扩展名）
        
        Returns:
            dict: 包含删除确认消息
        
        Raises:
            HTTPException: 404 - 文件不存在
        
        Example:
            DELETE /api/plans/resources/login.json
        """
        logger.info(f"API: 删除资源文件 - {filename}")
        
        # 防止路径穿越：验证文件路径在合法目录内
        safe_filename = re.sub(r'[^\w\u4e00-\u9fff\-]', '_', filename.replace('.json', '')) + '.json'
        file_path = (RESOURCES_PLANS_DIR / safe_filename).resolve()
        if not str(file_path).startswith(str(RESOURCES_PLANS_DIR.resolve())):
            logger.warning(f"API: 资源文件路径不合法 - {filename}")
            raise HTTPException(status_code=403, detail="Invalid filename")
        
        if not file_path.exists() or not file_path.is_file():
            logger.warning(f"API: 资源文件不存在 - {filename}")
            raise HTTPException(status_code=404, detail="Plan resource not found")
        
        file_path.unlink()
        
        logger.info(f"API: 资源文件已删除 - {filename}")
        return {"message": "Plan resource deleted", "filename": filename}
    
    @app.put("/api/plans/resources/{filename}")
    async def update_plan_resource(filename: str, body: PlanResourceUpdateRequest):
        """
        更新资源文件
        
        更新资源计划的内容或重命名类别。
        
        Args:
            filename: str - 资源文件名（包含.json扩展名）
            body: PlanResourceUpdateRequest - 包含 category（可选）和 cases（可选）
        
        Returns:
            dict: 包含更新后的文件名、类别、用例总数、bundle列表
        
        Raises:
            HTTPException: 404 - 文件不存在
            HTTPException: 409 - 新类别名称已存在
        
        Example:
            PUT /api/plans/resources/login.json
            {
                "category": "登录测试_v2",
                "cases": [...]
            }
        """
        logger.info(f"API: 更新资源文件 - {filename}")
        
        # 防止路径穿越：验证文件路径在合法目录内
        safe_filename = re.sub(r'[^\w\u4e00-\u9fff\-]', '_', filename.replace('.json', '')) + '.json'
        file_path = (RESOURCES_PLANS_DIR / safe_filename).resolve()
        if not str(file_path).startswith(str(RESOURCES_PLANS_DIR.resolve())):
            logger.warning(f"API: 资源文件路径不合法 - {filename}")
            raise HTTPException(status_code=403, detail="Invalid filename")
        
        if not file_path.exists() or not file_path.is_file():
            logger.warning(f"API: 资源文件不存在 - {filename}")
            raise HTTPException(status_code=404, detail="Plan resource not found")
        
        # 加载旧数据
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()
            content = _strip_bom(content)
            old_cases = json.loads(content)
        
        # 决定是否更新用例
        new_cases = body.cases if body.cases is not None else old_cases
        
        # 确保每个用例有 uuid
        if isinstance(new_cases, list):
            _ensure_case_uuids(new_cases)
        
        # 决定是否重命名
        if body.category and body.category != file_path.stem:
            safe_new_category = re.sub(r'[^\w\u4e00-\u9fff\-]', '_', body.category)
            new_filename = safe_new_category + ".json"
            new_path = (RESOURCES_PLANS_DIR / new_filename).resolve()
            if not str(new_path).startswith(str(RESOURCES_PLANS_DIR.resolve())):
                logger.warning(f"API: 新类别路径不合法 - {body.category}")
                raise HTTPException(status_code=403, detail="Invalid category name")
            
            if new_path.exists() and new_path != file_path:
                logger.warning(f"API: 新类别名称已存在 - {new_filename}")
                raise HTTPException(status_code=409, detail="Category name already exists")
            
            # 保存到新文件
            with open(new_path, "w", encoding="utf-8") as f:
                json.dump(new_cases, f, ensure_ascii=False, indent=2)
            
            # 删除旧文件（如果新旧路径不同）
            if new_path != file_path:
                file_path.unlink()
                logger.info(f"API: 旧文件已删除 - {filename}")
            
            filename = new_filename
            category = body.category
        else:
            # 只更新内容，不重命名
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(new_cases, f, ensure_ascii=False, indent=2)
            
            category = file_path.stem
        
        # 统计bundle列表
        bundles = set()
        for c in new_cases:
            if isinstance(c, dict) and c.get("bundle_name"):
                bundles.add(c["bundle_name"])
        
        logger.info(f"API: 资源文件已更新 - {filename}，用例数：{len(new_cases)}")
        
        return {
            "filename": filename,
            "category": category,
            "total_cases": len(new_cases),
            "bundles": list(bundles),
        }
    
    logger.info("资源管理路由已注册（5个端点）")