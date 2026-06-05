"""
数据分析路由

提供测试执行数据分析相关的 API 接口，包括：
- 错误聚合分析
- 趋势数据分析
- 执行概览统计
"""

import json
from datetime import datetime, timedelta
from pathlib import Path
from fastapi import FastAPI

from logger import logger
from services.analytics_service import AnalyticsService


def register_analytics_routes(app: FastAPI, analytics_service: AnalyticsService, plans_store: dict, tasks_store: dict):
    """
    注册数据分析相关路由
    
    Args:
        app: FastAPI 应用实例
        analytics_service: 分析服务实例
        plans_store: 计划数据存储字典
        tasks_store: 任务数据存储字典
    """
    
    @app.get("/api/analytics/errors")
    async def get_error_aggregation():
        """
        获取错误聚合分析
        
        统计所有失败用例的错误原因，按错误类型聚合。
        返回错误类型、发生次数、占比、以及具体的失败用例列表。
        
        Returns:
            dict: 包含：
                - total_failures: 总失败数
                - error_groups: 错误类型数
                - errors: 错误列表，每个元素包含：
                    - reason: 错误原因（清理后的）
                    - count: 发生次数
                    - percentage: 占比
                    - occurrences: 具体失败用例（最多10个）
        
        Example:
            GET /api/analytics/errors
        """
        logger.info("API: 获取错误聚合分析")
        
        result = analytics_service.get_error_aggregation(plans_store, tasks_store)
        logger.info(f"API: 错误聚合完成 - 总失败数：{result['total_failures']}，错误类型：{result['error_groups']}")
        
        return result
    
    @app.get("/api/analytics/trends")
    async def get_analytics_trends(days: int = 30):
        # 限制 days 参数范围，防止过大导致内存和计算开销
        days = max(1, min(days, 365))
        """
        获取趋势数据
        
        统计最近N天的任务和用例执行趋势，包括：
        - 每日任务数、完成数、失败数
        - 每日用例数、通过数、失败数
        - 执行时长分布（按时间段分组）
        - 状态分布（PASS/FAIL/UNKNOWN）
        
        Args:
            days: int - 统计天数（默认30天）
        
        Returns:
            dict: 包含：
                - daily_tasks: 每日任务统计列表
                - daily_cases: 每日用例统计列表
                - duration_distribution: 执行时长分布
                - status_distribution: 状态分布
        
        Example:
            GET /api/analytics/trends?days=30
        """
        logger.info(f"API: 获取趋势数据 - 天数：{days}")
        
        now = datetime.now()
        start_date = now - timedelta(days=days)
        
        # 初始化每日统计数据
        daily_tasks: dict[str, dict] = {}
        daily_cases: dict[str, dict] = {}
        
        for i in range(days):
            d = start_date + timedelta(days=i)
            key = d.strftime("%Y-%m-%d")
            daily_tasks[key] = {"date": key, "total": 0, "completed": 0, "failed": 0}
            daily_cases[key] = {"date": key, "total": 0, "pass": 0, "fail": 0, "unknown": 0}
        
        # 统计任务趋势
        for task in tasks_store.values():
            created = task.get("created_at", "")
            if not created:
                continue
            
            date_key = created[:10]
            if date_key not in daily_tasks:
                continue
            
            daily_tasks[date_key]["total"] += 1
            if task.get("status") == "completed":
                daily_tasks[date_key]["completed"] += 1
            elif task.get("status") in ("cancelled", "failed"):
                daily_tasks[date_key]["failed"] += 1
        
        # 统计用例趋势
        for plan_id, plan in plans_store.items():
            task_dir = plan.get("task_dir")
            if not task_dir:
                continue
            
            jsonl_file = Path(task_dir) / "task_results.jsonl"
            if not jsonl_file.exists():
                continue
            
            try:
                with open(jsonl_file, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        
                        try:
                            item = json.loads(line)
                            start_time = item.get("start_time", "")
                            
                            if not start_time:
                                continue
                            
                            date_key = start_time[:10]
                            if date_key not in daily_cases:
                                continue
                            
                            daily_cases[date_key]["total"] += 1
                            status = item.get("status", "UNKNOWN")
                            
                            if status == "PASS":
                                daily_cases[date_key]["pass"] += 1
                            elif status == "FAIL":
                                daily_cases[date_key]["fail"] += 1
                            else:
                                daily_cases[date_key]["unknown"] += 1
                        except json.JSONDecodeError:
                            continue
            except Exception:
                continue
        
        # 统计执行时长分布
        all_durations = []
        status_distribution = {"PASS": 0, "FAIL": 0, "UNKNOWN": 0}
        
        for plan_id, plan in plans_store.items():
            task_dir = plan.get("task_dir")
            if not task_dir:
                continue
            
            jsonl_file = Path(task_dir) / "task_results.jsonl"
            if not jsonl_file.exists():
                continue
            
            try:
                with open(jsonl_file, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        
                        try:
                            item = json.loads(line)
                            status = item.get("status", "UNKNOWN")
                            dur = item.get("duration_seconds", 0)
                            
                            if status == "PASS" and dur and dur > 0:
                                all_durations.append(dur)
                            
                            if status in status_distribution:
                                status_distribution[status] += 1
                        except json.JSONDecodeError:
                            continue
            except Exception:
                continue
        
        # 分组统计执行时长
        duration_buckets = [
            {"label": "<30s", "min": 0, "max": 30, "count": 0},
            {"label": "30s-1m", "min": 30, "max": 60, "count": 0},
            {"label": "1-2m", "min": 60, "max": 120, "count": 0},
            {"label": "2-5m", "min": 120, "max": 300, "count": 0},
            {"label": "5-10m", "min": 300, "max": 600, "count": 0},
            {"label": ">10m", "min": 600, "max": float('inf'), "count": 0},
        ]
        
        for dur in all_durations:
            for bucket in duration_buckets:
                if bucket["min"] <= dur < bucket["max"]:
                    bucket["count"] += 1
                    break
        
        logger.info(f"API: 趋势数据统计完成 - 任务数：{len(daily_tasks)}，用例数：{len(daily_cases)}")
        
        return {
            "daily_tasks": list(daily_tasks.values()),
            "daily_cases": list(daily_cases.values()),
            "duration_distribution": [{"label": b["label"], "count": b["count"]} for b in duration_buckets],
            "status_distribution": status_distribution,
        }
    
    @app.get("/api/analytics/overview")
    async def get_analytics_overview():
        """
        获取执行概览
        
        统计测试执行的总体情况，包括：
        - 总任务数、完成数、失败数
        - 总计划数
        - 总用例执行数、通过数、失败数
        - 通过率、平均执行时长
        
        Returns:
            dict: 包含总体统计数据的字典
        
        Example:
            GET /api/analytics/overview
        """
        logger.info("API: 获取执行概览")
        
        result = analytics_service.get_analytics_overview(plans_store, tasks_store)
        logger.info(f"API: 执行概览完成 - 总任务：{result['total_tasks']}，总用例：{result['total_cases_executed']}")
        
        return result
    
    logger.info("数据分析路由已注册（3个端点）")