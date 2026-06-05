"""
批量计划管理服务

负责计划的 CRUD 操作。计划是用例的持久化分组模板，不包含执行逻辑。
执行由 TaskService 驱动。
"""

import json
from datetime import datetime
from pathlib import Path

from logger import logger
from constants import PLANS_DIR
from models.batch_models import BatchPlanRequest, BatchPlan


class PlanService:
    """批量计划管理服务（纯 CRUD）"""
    
    def __init__(self, plans_store: dict):
        self.plans_store = plans_store
        logger.info("计划服务初始化完成")
    
    def save_plan(self, plan_id: str, data: dict):
        """保存计划数据到文件"""
        with open(PLANS_DIR / f"{plan_id}.json", "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        logger.debug(f"计划数据已保存：{plan_id}")
    
    def load_all_plans(self):
        """加载所有计划数据"""
        logger.info("开始加载所有计划数据")
        for plan_file in PLANS_DIR.glob("*.json"):
            try:
                with open(plan_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.plans_store[data["plan_id"]] = data
            except Exception as e:
                logger.warning(f"加载计划文件失败 {plan_file}: {e}")
        logger.info(f"计划数据加载完成，共 {len(self.plans_store)} 个计划")
    
    def create_plan(self, request: BatchPlanRequest) -> BatchPlan:
        """
        创建计划（只保存元数据，不执行）
        
        Args:
            request: 计划请求对象
        
        Returns:
            BatchPlan: 新创建的计划对象
        """
        logger.info(f"创建计划：{request.category}")
        
        now_dt = datetime.now()
        plan_id = now_dt.strftime("%Y%m%d_%H%M%S_") + f"{now_dt.microsecond // 1000:03d}"
        now = now_dt.isoformat()
        
        plan_data = {
            "plan_id": plan_id,
            "category": request.category,
            "testcases_path": request.testcases_path,
            "created_at": now,
            "updated_at": now,
        }
        
        self.plans_store[plan_id] = plan_data
        self.save_plan(plan_id, plan_data)
        
        logger.info(f"计划创建成功：{plan_id}")
        return BatchPlan(**plan_data)
    
    def get_plan(self, plan_id: str) -> dict | None:
        """获取计划数据"""
        return self.plans_store.get(plan_id)
    
    def delete_plan(self, plan_id: str) -> bool:
        """删除计划"""
        if plan_id not in self.plans_store:
            return False
        self.plans_store.pop(plan_id)
        (PLANS_DIR / f"{plan_id}.json").unlink(missing_ok=True)
        logger.info(f"计划已删除：{plan_id}")
        return True
