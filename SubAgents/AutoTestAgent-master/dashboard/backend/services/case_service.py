"""
用例管理服务

负责测试用例的创建、查询、更新、删除和AI解析。
"""

import json
import re
import uuid
from pathlib import Path
from typing import Optional
from logger import logger
from constants import RESOURCES_CASES_DIR, RESOURCES_PLANS_DIR, VALID_DOMAINS, DOMAIN_FILE_MAP
from AutoTest.common.config import config_manager
from AutoTest.common.model_factory import create_client_from_dict
from models.case_models import CaseRequest, UpdateCaseRequest, BatchDeleteCasesRequest, AIParseCasesRequest
from utils.report_utils import _strip_bom


class CaseService:
    """用例管理服务"""
    
    def create_case(self, request: CaseRequest) -> dict:
        """创建测试用例"""
        logger.info(f"创建用例：{request.domain} - {request.app_name}")
        
        if request.domain not in VALID_DOMAINS:
            raise ValueError(f"Invalid domain. Valid: {VALID_DOMAINS}")
        
        # 确保目录存在
        RESOURCES_CASES_DIR.mkdir(parents=True, exist_ok=True)
        
        filename = DOMAIN_FILE_MAP.get(request.domain, request.domain.lower()) + ".json"
        file_path = RESOURCES_CASES_DIR / filename
        
        cases = []
        if file_path.exists():
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
                if content.startswith("\ufeff"):
                    content = content[1:]
                cases = json.loads(content)
        
        case_data = {
            "uuid": str(uuid.uuid4()),
            "app_name": request.app_name,
            "bundle_name": request.bundle_name,
            "original_content": request.original_content,
            "test_steps": request.test_steps,
            "domain": request.domain,
        }
        
        cases.append(case_data)
        
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(cases, f, ensure_ascii=False, indent=2)
        
        logger.info(f"用例创建成功，索引：{len(cases) - 1}")
        return {**case_data, "_source": file_path.stem, "_index": len(cases) - 1}
    
    def list_cases(self, domain: Optional[str] = None, app_name: Optional[str] = None, bundle_name: Optional[str] = None) -> list:
        """查询用例列表"""
        logger.info(f"查询用例列表，domain={domain}, app_name={app_name}")
        
        all_cases = []
        for json_file in sorted(RESOURCES_CASES_DIR.glob("*.json")):
            try:
                with open(json_file, "r", encoding="utf-8") as f:
                    content = f.read()
                    if content.startswith("\ufeff"):
                        content = content[1:]
                    cases = json.loads(content)
                    
                    if isinstance(cases, list):
                        # 为缺少 uuid 的用例补充
                        modified = False
                        for c in cases:
                            if not c.get("uuid"):
                                c["uuid"] = str(uuid.uuid4())
                                modified = True
                        if modified:
                            with open(json_file, "w", encoding="utf-8") as fw:
                                json.dump(cases, fw, ensure_ascii=False, indent=2)
                        
                        for idx, c in enumerate(cases):
                            item = {**c, "_source": json_file.stem, "_index": idx}
                            
                            if domain and c.get("domain", "") != domain:
                                continue
                            if app_name and c.get("app_name", "") != app_name:
                                continue
                            if bundle_name and c.get("bundle_name", "") != bundle_name:
                                continue
                            
                            all_cases.append(item)
            except Exception as e:
                logger.warning(f"加载用例文件失败 {json_file}: {e}")
        
        logger.info(f"查询到 {len(all_cases)} 个用例")
        return all_cases
    
    def _sync_to_plans(self, updated_cases: list[dict], deleted_uuids: list[str] | None = None):
        if not RESOURCES_PLANS_DIR.exists():
            return
        for plan_file in RESOURCES_PLANS_DIR.glob("*.json"):
            try:
                with open(plan_file, "r", encoding="utf-8") as f:
                    content = f.read()
                    if content.startswith("\ufeff"):
                        content = content[1:]
                    plan_cases = json.loads(content)
                if not isinstance(plan_cases, list):
                    continue
                modified = False
                if deleted_uuids:
                    new_plan_cases = [c for c in plan_cases if c.get("uuid") not in deleted_uuids]
                    if len(new_plan_cases) != len(plan_cases):
                        plan_cases = new_plan_cases
                        modified = True
                for uc in updated_cases:
                    uc_uuid = uc.get("uuid")
                    if not uc_uuid:
                        continue
                    for i, pc in enumerate(plan_cases):
                        if pc.get("uuid") == uc_uuid:
                            plan_cases[i] = {**pc, **{k: v for k, v in uc.items() if k != "uuid"}}
                            modified = True
                if modified:
                    with open(plan_file, "w", encoding="utf-8") as f:
                        json.dump(plan_cases, f, ensure_ascii=False, indent=2)
                    logger.info(f"已同步计划资源文件：{plan_file.name}")
            except Exception as e:
                logger.warning(f"同步计划资源失败 {plan_file}: {e}")

    def update_case(self, request: UpdateCaseRequest) -> dict:
        """更新测试用例"""
        logger.info(f"更新用例：{request.source}[{request.index}]")
        
        if request.domain not in VALID_DOMAINS:
            raise ValueError(f"Invalid domain. Valid: {VALID_DOMAINS}")
        
        # 防止路径穿越：验证 source 为合法文件名
        if not re.match(r'^[\w\u4e00-\u9fff\-]+$', request.source):
            raise ValueError("Invalid source name")
        json_file = RESOURCES_CASES_DIR / f"{request.source}.json"
        json_file = json_file.resolve()
        if not str(json_file).startswith(str(RESOURCES_CASES_DIR.resolve())):
            raise ValueError("Invalid source path")
        if not json_file.exists():
            raise ValueError("Case file not found")
        
        with open(json_file, "r", encoding="utf-8") as f:
            content = f.read()
            content = _strip_bom(content)
            cases = json.loads(content)
        
        if not isinstance(cases, list) or request.index < 0 or request.index >= len(cases):
            raise ValueError("Case not found")
        
        # 保留原有 uuid 和其他字段（如 annotation 等）
        old_case = cases[request.index]
        old_uuid = old_case.get("uuid", str(uuid.uuid4()))
        cases[request.index] = {
            **old_case,
            "uuid": old_uuid,
            "app_name": request.app_name,
            "bundle_name": request.bundle_name,
            "original_content": request.original_content,
            "test_steps": request.test_steps,
            "domain": request.domain,
        }
        
        with open(json_file, "w", encoding="utf-8") as f:
            json.dump(cases, f, ensure_ascii=False, indent=2)
        
        self._sync_to_plans([cases[request.index]])
        logger.info(f"用例更新成功")
        return {**cases[request.index], "_source": request.source, "_index": request.index}
    
    async def ai_parse_cases(self, request: AIParseCasesRequest) -> dict:
        """AI解析测试用例"""
        logger.info(f"AI解析用例，内容长度：{len(request.content)}")
        
        config_manager.load_file_config()
        config = config_manager.get_effective_config()
        
        model_name = config.decision_model_name
        base_url = config.decision_base_url
        api_key = config.decision_api_key
        
        if not model_name or not api_key:
            raise ValueError("未配置决策模型，请在配置中设置 decision_model")

        client, _ = create_client_from_dict({
            "name": model_name,
            "base_url": base_url,
            "api_key": api_key,
            "api_version": config.decision_api_version,
            "temperature": config.decision_temperature,
            "top_p": config.decision_top_p,
            "frequency_penalty": config.decision_frequency_penalty,
            "max_token": config.decision_max_token,
        })
        
        system_prompt = """你是一个测试用例解析专家。请将用户输入的任意文本内容解析为结构化的测试用例。

## 输出格式要求
请严格输出一个 JSON 数组，每个元素是一个测试用例，包含以下字段：
- app_name: 应用名称（字符串）
- bundle_name: 应用包名（字符串，如果无法推断则留空）
- original_content: 原始内容（字符串，必须原样保留用户输入的完整文本）
- test_steps: 测试步骤（字符串，基于原始内容优化后的结构化步骤）

## 规则
1. 如果用户输入包含多个测试场景，拆分为多个用例
2. original_content 必须逐字保留用户原始输入
3. 只输出 JSON 数组，不要输出其他任何内容"""
        
        try:
            response = await client.chat.completions.create(
                model=model_name,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": request.content},
                ],
                temperature=0.1,
                max_tokens=4096,
            )
            
            content = response.choices[0].message.content
            if not content:
                raise ValueError("AI 返回内容为空")
            
            raw = content.strip()
            if raw.startswith("```"):
                raw = re.sub(r"^```(?:json)?\s*", "", raw)
                raw = re.sub(r"\s*```$", "", raw)
            
            cases = json.loads(raw)
            if not isinstance(cases, list):
                cases = [cases]
            
            result = []
            for c in cases:
                result.append({
                    "app_name": c.get("app_name", ""),
                    "bundle_name": c.get("bundle_name", ""),
                    "original_content": c.get("original_content", ""),
                    "test_steps": c.get("test_steps", ""),
                })
            
            logger.info(f"AI解析成功，生成 {len(result)} 个用例")
            return {"cases": result}
        
        except json.JSONDecodeError as e:
            logger.error(f"解析AI响应失败: {e}")
            raise ValueError("AI 返回内容无法解析为 JSON")
        except Exception as e:
            logger.exception(f"AI解析失败: {e}")
            raise ValueError(f"AI 解析失败: {str(e)}")
