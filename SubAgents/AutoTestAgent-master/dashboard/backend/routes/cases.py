"""
用例管理路由

提供测试用例管理相关的 API 接口，包括：
- 创建、查询、更新、删除测试用例
- 查询应用列表、域名列表
- AI解析测试用例
- 查询用例执行历史
"""

import json
import re
from pathlib import Path
from typing import Literal, Optional
from fastapi import FastAPI, HTTPException, Query

from logger import logger
from constants import RESOURCES_CASES_DIR, VALID_DOMAINS
from models.case_models import CaseRequest, UpdateCaseRequest, BatchDeleteCasesRequest, AIParseCasesRequest
from models.batch_models import CaseAnnotation
from models.pagination import PaginatedResponse
from utils.report_utils import load_annotations, save_annotation, _strip_bom
from services.case_service import CaseService


def register_cases_routes(app: FastAPI, case_service: CaseService, plans_store: dict, task_service=None):
    """
    注册用例管理相关路由
    
    Args:
        app: FastAPI 应用实例
        case_service: 用例服务实例
        plans_store: 计划数据存储字典（用于获取执行历史）
    """
    
    @app.post("/api/cases")
    async def create_case(body: CaseRequest):
        """
        创建测试用例

        创建新的测试用例，保存到对应域名的JSON文件中。

        Args:
            body: CaseRequest - 包含应用名、包名、原始内容、测试步骤、域名

        Returns:
            dict: 包含创建的用例数据和文件来源、索引信息

        Raises:
            HTTPException: 400 - 域名无效

        Example:
            POST /api/cases
            {
                "app_name": "微信",
                "bundle_name": "com.tencent.mm",
                "original_content": "测试登录功能",
                "test_steps": "1. 打开微信\\n2. 点击登录",
                "domain": "AICoding"
            }
        """
        logger.info(f"API: 创建测试用例 - 应用：{body.app_name}，域名：{body.domain}")

        try:
            result = case_service.create_case(body)
            logger.info(f"API: 用例创建成功 - 索引：{result['_index']}")
            return result
        except ValueError as e:
            logger.warning(f"API: 创建用例失败 - {e}")
            raise HTTPException(status_code=400, detail=str(e))
    
    @app.get("/api/cases")
    async def list_cases(
        domain: Optional[str] = None,
        app_name: Optional[str] = None,
        bundle_name: Optional[str] = None,
        page: Optional[int] = None,
        page_size: Optional[int] = None,
        sort_by: Optional[Literal["pass_rate", "total_runs", "avg_duration"]] = Query(None),
        sort_order: Optional[Literal["asc", "desc"]] = Query("desc"),
    ):
        """
        查询用例列表

        支持分页、服务端过滤和排序。不传 page/page_size 时返回全量列表（向后兼容）。

        Args:
            domain: 域名过滤
            app_name: 应用名过滤
            bundle_name: 包名过滤
            page: 页码（从 1 开始）
            page_size: 每页大小
            sort_by: 排序字段（pass_rate, total_runs, avg_duration）
            sort_order: 排序方向（asc, desc）
        """
        logger.info(f"API: 查询用例列表 - domain={domain}, app_name={app_name}, bundle_name={bundle_name}, sort_by={sort_by}, sort_order={sort_order}")

        result = case_service.list_cases(domain, app_name, bundle_name)

        # 合并标注数据
        annotations = load_annotations()
        for case in result:
            case_uuid = case.get("uuid", "")
            if case_uuid:
                ann = annotations.get(case_uuid)
                if ann:
                    case["annotation"] = ann

        # 排序：合并执行历史后按指定字段排序
        if sort_by and task_service is not None:
            history = task_service.get_cases_execution_status()
            for case in result:
                test_steps = case.get("test_steps", "")
                hist = history.get(test_steps)
                if hist:
                    case["pass_rate"] = hist.get("pass_rate", -1)
                    case["total_runs"] = hist.get("total_runs", 0)
                    case["avg_duration"] = hist.get("avg_duration", 0)
                else:
                    case["pass_rate"] = -1
                    case["total_runs"] = 0
                    case["avg_duration"] = 0

            reverse = sort_order != "asc"
            # 无执行历史的用例始终排在末尾，不受排序方向影响
            has_history = [c for c in result if c.get("total_runs", 0) > 0]
            no_history = [c for c in result if c.get("total_runs", 0) == 0]
            if sort_by == "pass_rate":
                has_history.sort(key=lambda c: c.get("pass_rate", -1), reverse=reverse)
            elif sort_by == "total_runs":
                has_history.sort(key=lambda c: c.get("total_runs", 0), reverse=reverse)
            elif sort_by == "avg_duration":
                has_history.sort(key=lambda c: c.get("avg_duration", 0), reverse=reverse)
            result = has_history + no_history

        logger.info(f"API: 查询到 {len(result)} 个用例")

        # 无分页参数时返回全量列表（向后兼容）
        if page is None or page_size is None:
            return result

        total = len(result)
        page = max(1, page)
        page_size = max(1, min(page_size, 100))
        start = (page - 1) * page_size
        items = result[start:start + page_size]

        return PaginatedResponse(items=items, total=total, page=page, page_size=page_size)
    
    @app.get("/api/cases/domains")
    async def list_domains():
        """
        获取域名列表
        
        返回所有支持的有效域名列表。
        
        Returns:
            list[str]: 域名列表
        
        Example:
            GET /api/cases/domains
        """
        logger.info("API: 查询域名列表")
        return VALID_DOMAINS
    
    @app.get("/api/cases/apps")
    async def list_apps():
        """
        获取应用列表
        
        从所有用例文件中提取应用名称列表。
        
        Returns:
            list[str]: 应用名称列表，按字母排序
        
        Example:
            GET /api/cases/apps
        """
        logger.info("API: 查询应用列表")
        
        apps = set()
        
        for json_file in RESOURCES_CASES_DIR.glob("*.json"):
            try:
                with open(json_file, "r", encoding="utf-8") as f:
                    content = f.read()
                    content = _strip_bom(content)
                    cases = json.loads(content)
                    
                    if isinstance(cases, list):
                        for c in cases:
                            a = c.get("app_name", "")
                            if a:
                                apps.add(a)
            except Exception as e:
                logger.warning(f"API: 加载用例文件失败 - {json_file}: {e}")
                continue
        
        result = sorted(apps)
        logger.info(f"API: 返回 {len(result)} 个应用")
        return result
    
    @app.put("/api/cases")
    async def update_case(body: UpdateCaseRequest):
        """
        更新测试用例
        
        更新指定索引位置的测试用例内容。
        
        Args:
            request: UpdateCaseRequest - 包含用例数据和文件来源、索引
        
        Returns:
            dict: 包含更新后的用例数据
        
        Raises:
            HTTPException: 400 - 域名无效
            HTTPException: 404 - 文件不存在或用例不存在
        
        Example:
            PUT /api/cases
            {
                "app_name": "微信",
                "bundle_name": "com.tencent.mm",
                "original_content": "测试登录功能_v2",
                "test_steps": "更新后的步骤",
                "domain": "AICoding",
                "_source": "aicoding",
                "_index": 0
            }
        """
        logger.info(f"API: 更新测试用例 - 文件：{body.source}，索引：{body.index}")
        
        try:
            result = case_service.update_case(body)
            logger.info(f"API: 用例更新成功")
            return result
        except ValueError as e:
            if "Invalid domain" in str(e):
                logger.warning(f"API: 更新用例失败 - {e}")
                raise HTTPException(status_code=400, detail=str(e))
            else:
                logger.warning(f"API: 更新用例失败 - {e}")
                raise HTTPException(status_code=404, detail=str(e))
    
    @app.delete("/api/cases/batch")
    async def batch_delete_cases(body: BatchDeleteCasesRequest):
        """
        批量删除用例
        
        删除多个测试用例，按文件分组批量处理。
        
        Args:
            request: BatchDeleteCasesRequest - 包含要删除的用例列表（每个元素包含 _source 和 _index）
        
        Returns:
            dict: 包含已删除的用例列表
        
        Example:
            DELETE /api/cases/batch
            {
                "items": [
                    {"_source": "aicoding", "_index": 0},
                    {"_source": "aicoding", "_index": 1}
                ]
            }
        """
        logger.info(f"API: 批量删除用例 - 数量：{len(body.items)}")
        
        deleted = []
        file_changes: dict[str, set[int]] = {}
        
        # 按文件分组
        for item in body.items:
            source = item.get("_source", "")
            index = item.get("_index")
            
            if source and index is not None:
                if source not in file_changes:
                    file_changes[source] = set()
                file_changes[source].add(index)
        
        deleted_uuids = []
        
        # 批量删除
        for source, indices in file_changes.items():
            # 防止路径穿越：验证 source 为合法文件名
            if not re.match(r'^[\w\u4e00-\u9fff\-]+$', source):
                logger.warning(f"API: 非法 source 名称 - {source}")
                continue
            json_file = RESOURCES_CASES_DIR / f"{source}.json"
            json_file = json_file.resolve()
            if not str(json_file).startswith(str(RESOURCES_CASES_DIR.resolve())):
                logger.warning(f"API: 非法文件路径 - {source}")
                continue
            
            if not json_file.exists():
                logger.warning(f"API: 文件不存在 - {source}")
                continue
            
            # 加载文件
            with open(json_file, "r", encoding="utf-8") as f:
                content = f.read()
                content = _strip_bom(content)
                cases = json.loads(content)
            
            if not isinstance(cases, list):
                logger.warning(f"API: 文件格式错误 - {source}")
                continue
            
            for idx in indices:
                if 0 <= idx < len(cases):
                    case_uuid = cases[idx].get("uuid")
                    if case_uuid:
                        deleted_uuids.append(case_uuid)
            
            # 过滤要删除的用例
            new_cases = [c for i, c in enumerate(cases) if i not in indices]
            removed_count = len(cases) - len(new_cases)
            
            if removed_count > 0:
                # 保存更新后的文件
                with open(json_file, "w", encoding="utf-8") as f:
                    json.dump(new_cases, f, ensure_ascii=False, indent=2)
                
                for idx in indices:
                    deleted.append({"_source": source, "_index": idx})
                
                logger.info(f"API: 文件 {source} 已删除 {removed_count} 个用例")
        
        if deleted_uuids:
            case_service._sync_to_plans([], deleted_uuids)
        
        logger.info(f"API: 批量删除完成，已删除 {len(deleted)} 个用例")
        return {"deleted": deleted}
    
    @app.post("/api/cases/ai-parse")
    async def ai_parse_cases(body: AIParseCasesRequest):
        """
        AI解析测试用例
        
        使用AI模型将文本内容解析为结构化的测试用例。
        
        Args:
            body: AIParseCasesRequest - 包含待解析的文本内容
        
        Returns:
            dict: 包含解析后的用例列表
        
        Raises:
            HTTPException: 400 - 模型未配置或AI返回内容无法解析
            HTTPException: 422 - AI返回内容为空或无法解析为JSON
            HTTPException: 500 - AI解析失败
        
        Example:
            POST /api/cases/ai-parse
            {
                "content": "测试微信登录功能：\\n1. 打开微信\\n2. 输入账号密码\\n3. 点击登录按钮\\n4. 验证登录成功"
            }
        """
        logger.info(f"API: AI解析测试用例 - 内容长度：{len(body.content)}")
        
        try:
            result = await case_service.ai_parse_cases(body)
            logger.info(f"API: AI解析成功 - 生成 {len(result['cases'])} 个用例")
            return result
        except ValueError as e:
            if "未配置模型" in str(e):
                logger.warning(f"API: AI解析失败 - {e}")
                raise HTTPException(status_code=400, detail=str(e))
            elif "无法解析为 JSON" in str(e):
                logger.warning(f"API: AI解析失败 - {e}")
                raise HTTPException(status_code=422, detail=str(e))
            else:
                logger.error(f"API: AI解析失败 - {e}")
                raise HTTPException(status_code=500, detail=str(e))
    
    @app.put("/api/cases/{case_uuid}/annotation")
    async def annotate_case(case_uuid: str, annotation: CaseAnnotation):
        """
        标注用例结果

        保存人工对用例的确认结果和准确性评价，绑定到用例 uuid。

        Args:
            case_uuid: 用例唯一标识符
            annotation: 标注数据

        Returns:
            dict: 保存后的标注数据
        """
        logger.info(f"API: 标注用例 - uuid：{case_uuid}")
        ann_data = annotation.model_dump()
        saved = await save_annotation(case_uuid, ann_data)
        return saved

    @app.get("/api/cases/{case_uuid}/annotation")
    async def get_case_annotation(case_uuid: str):
        """
        获取用例标注

        Args:
            case_uuid: 用例唯一标识符

        Returns:
            dict: 标注数据，无标注时返回空对象
        """
        annotations = load_annotations()
        ann = annotations.get(case_uuid)
        if ann:
            return ann
        return {}

    @app.get("/api/cases/history")
    async def get_cases_execution_history():
        """
        获取用例执行历史
        
        统计所有用例的历史执行情况，包括执行次数、通过率、执行时长、token消耗等。
        
        Returns:
            dict: 用例历史数据，key为test_steps，value包含：
                - total_runs: 总执行次数
                - pass_count: 通过次数
                - fail_count: 失败次数
                - pass_rate: 通过率
                - avg_duration: 平均执行时长
                - max_duration: 最大执行时长
                - min_duration: 最小执行时长
                - total_tokens: 总token消耗
                - avg_tokens: 平均token消耗
                - max_tokens: 最大token消耗
                - last_run: 最后执行记录
                - runs: 执行记录列表
        
        Example:
            GET /api/cases/history
        """
        logger.info("API: 获取用例执行历史")
        
        if task_service is None:
            return {}
        
        return task_service.get_cases_execution_status()
    
    logger.info("用例管理路由已注册（8个端点）")