"""
对比组管理服务

负责对比组的创建、状态聚合、对比报告生成和删除操作。
每个对比变体是独立的 Task，通过 comparison_group_id 关联。
"""

import json
from datetime import datetime
from pathlib import Path

from logger import logger
from constants import COMPARISON_GROUPS_DIR
from models.comparison_models import (
    VariantConfig,
    ComparisonGroupRequest,
    ComparisonGroup,
)
from models.task_models import TaskRequest


class ComparisonService:
    """
    对比组管理服务

    处理对比组创建（创建 N 个独立任务 + 1 条分组记录）、状态聚合和报告生成。
    不处理任务执行、取消或恢复——这些是单任务操作，由 TaskService 负责。
    """

    def __init__(self, task_service, groups_store: dict):
        """
        初始化对比服务

        Args:
            task_service: TaskService 实例，用于创建和管理单个任务
            groups_store: 对比组内存缓存字典（group_id -> group_data）
        """
        self.task_service = task_service
        self.groups_store = groups_store
        logger.info("对比服务初始化完成")

    def _save_group(self, group: ComparisonGroup):
        """持久化对比组到磁盘并更新内存缓存"""
        group_file = COMPARISON_GROUPS_DIR / f"{group.group_id}.json"
        with open(group_file, "w", encoding="utf-8") as f:
            json.dump(group.model_dump(), f, ensure_ascii=False, indent=2)
        self.groups_store[group.group_id] = group.model_dump()
        logger.debug(f"对比组数据已保存：{group.group_id}")

    def load_all_groups(self):
        """从磁盘加载所有对比组数据到内存"""
        logger.info("开始加载所有对比组数据")
        for group_file in COMPARISON_GROUPS_DIR.glob("*.json"):
            try:
                with open(group_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.groups_store[data["group_id"]] = data
            except Exception as e:
                logger.warning(f"加载对比组文件失败 {group_file}: {e}")
        logger.info(f"对比组数据加载完成，共 {len(self.groups_store)} 个对比组")

    async def create_comparison_group(
        self, request: ComparisonGroupRequest
    ) -> ComparisonGroup:
        """
        创建对比组：N 个独立任务 + 1 条分组记录

        对每个变体：
        1. 构建 TaskRequest，包含 config_overrides 和 comparison_group_id
        2. 调用 task_service.create_task() 创建并排入执行队列
        3. 记录 task_id 到分组

        如果创建过程中部分失败，保存 status="partial" 和已创建的 task_ids。

        Args:
            request: 对比组创建请求

        Returns:
            ComparisonGroup: 包含所有 task_ids 的对比组记录（部分失败时返回 partial 状态）
        """
        now_dt = datetime.now()
        group_id = now_dt.strftime("%Y%m%d_%H%M%S_") + f"{now_dt.microsecond // 1000:03d}"
        now = now_dt.isoformat()

        group = ComparisonGroup(
            group_id=group_id,
            group_name=request.group_name,
            variants=request.variants,
            task_ids=[],
            status="pending",
            created_at=now,
        )

        creation_error = None
        try:
            for variant in request.variants:
                config_overrides = {}
                if variant.model_overrides:
                    config_overrides.update(variant.model_overrides)

                task_name = f"{request.group_name} - {variant.variant_name}"

                # prompt_version 不放入 config_overrides，作为独立字段传递
                task_request = TaskRequest(
                    task=request.group_name,
                    task_name=task_name,
                    cases=request.cases,
                    source_plans=request.source_plans,
                    source_cases=request.source_cases,
                    comparison_group_id=group_id,
                    config_overrides=config_overrides if config_overrides else None,
                    prompt_version=variant.prompt_version,
                )

                task_status = await self.task_service.create_task(task_request)
                group.task_ids.append(task_status.task_id)
        except Exception as e:
            creation_error = e
            group.status = "partial"
            logger.error(f"对比组 {group_id} 部分创建失败: {e}")

        self._save_group(group)

        if creation_error:
            logger.warning(
                f"对比组 {group_id} 创建完成（部分）："
                f"{len(group.task_ids)}/{len(request.variants)} 个任务"
            )
        else:
            logger.info(
                f"对比组创建成功：{group_id}，"
                f"共 {len(group.task_ids)} 个任务"
            )

        return group

    def get_group(self, group_id: str) -> ComparisonGroup | None:
        """
        获取对比组

        Args:
            group_id: 对比组 ID

        Returns:
            ComparisonGroup 或 None（不存在时）
        """
        data = self.groups_store.get(group_id)
        if data:
            return ComparisonGroup(**data)

        group_file = COMPARISON_GROUPS_DIR / f"{group_id}.json"
        if not group_file.exists():
            return None
        try:
            with open(group_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                self.groups_store[group_id] = data
                return ComparisonGroup(**data)
        except Exception as e:
            logger.warning(f"加载对比组 {group_id} 失败: {e}")
            return None

    def list_groups(self) -> list[ComparisonGroup]:
        """
        列出所有对比组

        Returns:
            按创建时间倒序排列的对比组列表
        """
        groups = []
        for data in self.groups_store.values():
            try:
                groups.append(ComparisonGroup(**data))
            except Exception as e:
                logger.warning(f"解析对比组数据失败: {e}")
        return sorted(groups, key=lambda g: g.created_at, reverse=True)

    def get_group_status(self, group_id: str) -> dict:
        """
        从成员任务状态推导对比组状态

        状态推导规则：
        - 全部 pending → "pending"
        - 任一 running/pending → "running"
        - 全部终态且至少一个成功 → "completed"
        - 全部终态且全部失败 → "failed"
        - 全部终态但无成功（如全取消） → "partial"

        Args:
            group_id: 对比组 ID

        Returns:
            包含 status 和 task_statuses 的字典
        """
        group = self.get_group(group_id)
        if not group:
            return {"status": "not_found"}

        task_statuses = []
        for task_id in group.task_ids:
            task_data = self.task_service.tasks_store.get(task_id)
            if task_data:
                task_statuses.append({
                    "task_id": task_id,
                    "task_name": task_data.get("task_name"),
                    "status": task_data.get("status"),
                    "result": task_data.get("result"),
                    "pass_count": task_data.get("pass_count"),
                    "fail_count": task_data.get("fail_count"),
                    "total_cases": task_data.get("total_cases"),
                })

        statuses = [t["status"] for t in task_statuses]
        terminal_states = ("completed", "failed", "cancelled", "interrupted")

        if all(s in terminal_states for s in statuses):
            any_succeeded = any(t["result"] == "success" for t in task_statuses)
            all_failed = all(t["result"] == "failed" for t in task_statuses)
            if all_failed:
                group_status = "failed"
            elif any_succeeded:
                group_status = "completed"
            else:
                group_status = "partial"
        elif any(s in ("running", "pending") for s in statuses):
            group_status = "running"
        else:
            group_status = "pending"

        return {
            "group_id": group_id,
            "group_name": group.group_name,
            "status": group_status,
            "task_statuses": task_statuses,
        }

    def generate_comparison_report(self, group_id: str) -> dict | None:
        """
        聚合所有成员任务结果生成对比报告

        报告包含：
        - summary: 每个变体的通过率、用例数等汇总信息
        - case_comparisons: 按 exec_index 匹配的用例级对比数据

        Args:
            group_id: 对比组 ID

        Returns:
            包含 summary 和 case_comparisons 的字典，group 不存在时返回 None
        """
        group = self.get_group(group_id)
        if not group:
            return None

        variant_results = []
        for idx, task_id in enumerate(group.task_ids):
            task_data = self.task_service.tasks_store.get(task_id)
            if not task_data:
                continue

            variant_config = group.variants[idx] if idx < len(group.variants) else None
            task_results = self.task_service.read_task_results(task_data)

            variant_results.append({
                "variant_name": variant_config.variant_name if variant_config else task_data.get("task_name", ""),
                "task_id": task_id,
                "status": task_data.get("status"),
                "result": task_data.get("result"),
                "pass_count": task_data.get("pass_count", 0),
                "fail_count": task_data.get("fail_count", 0),
                "total_cases": task_data.get("total_cases", 0),
                "task_results": task_results,
                "report_dir": task_data.get("report_dir"),
            })

        # 按 exec_index 匹配用例
        case_comparisons = {}
        for vr in variant_results:
            for tr in vr.get("task_results", []):
                exec_idx = tr.get("exec_index")
                case_name = tr.get("case_name", "")
                if exec_idx not in case_comparisons:
                    case_comparisons[exec_idx] = {
                        "exec_index": exec_idx,
                        "case_name": case_name,
                        "variants": {},
                    }
                case_comparisons[exec_idx]["variants"][vr["variant_name"]] = {
                    "status": tr.get("status"),
                    "duration_seconds": tr.get("duration_seconds"),
                    "reason": tr.get("reason"),
                    "report_dir": tr.get("report_dir"),
                }

        # 构建汇总数据
        summary = []
        for vr in variant_results:
            total = vr["total_cases"] or 1
            summary.append({
                "variant_name": vr["variant_name"],
                "task_id": vr["task_id"],
                "status": vr["status"],
                "pass_count": vr["pass_count"],
                "fail_count": vr["fail_count"],
                "total_cases": vr["total_cases"],
                "pass_rate": round(vr["pass_count"] / total * 100, 1) if total > 0 else 0,
            })

        return {
            "group_id": group_id,
            "group_name": group.group_name,
            "summary": summary,
            "case_comparisons": list(case_comparisons.values()),
        }

    async def delete_group(self, group_id: str, cascade: bool = True) -> dict:
        """
        删除对比组

        Args:
            group_id: 对比组 ID
            cascade: 为 True 时同时删除所有成员任务

        Returns:
            包含删除结果的字典

        Raises:
            ValueError: 对比组不存在时
        """
        group = self.get_group(group_id)
        if not group:
            raise ValueError("Comparison group not found")

        deleted_tasks = []
        if cascade:
            for task_id in group.task_ids:
                try:
                    await self.task_service.delete_task(task_id)
                    deleted_tasks.append(task_id)
                except Exception as e:
                    logger.warning(f"删除成员任务 {task_id} 失败: {e}")

        group_file = COMPARISON_GROUPS_DIR / f"{group_id}.json"
        group_file.unlink(missing_ok=True)
        self.groups_store.pop(group_id, None)

        logger.info(f"对比组已删除：{group_id}，级联删除 {len(deleted_tasks)} 个任务")
        return {"group_id": group_id, "deleted_tasks": deleted_tasks}
