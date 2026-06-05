"""
数据分析服务

负责测试执行数据的统计分析，包括错误聚合、趋势分析、概览等。
"""

import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from logger import logger


class AnalyticsService:
    """数据分析服务"""
    
    def get_error_aggregation(self, plans_store: dict, tasks_store: dict) -> dict:
        """获取错误聚合分析"""
        logger.info("开始错误聚合分析")
        
        error_groups: dict[str, list[dict]] = {}
        total_failures = 0
        
        # 分析计划中的失败用例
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
                            
                            if item.get("status") != "FAIL":
                                continue
                            
                            total_failures += 1
                            reason = item.get("reason", "未知原因")
                            if not reason:
                                reason = "未知原因"
                            
                            # 清理失败原因，提取核心信息
                            clean_reason = re.sub(r'[：:]\s*.*$', '', reason).strip()
                            clean_reason = re.sub(r'执行异常[：:]?\s*', '', clean_reason).strip()
                            
                            if len(clean_reason) > 60:
                                clean_reason = clean_reason[:60] + "..."
                            
                            if not clean_reason:
                                clean_reason = reason[:60] if len(reason) > 60 else reason
                            
                            if clean_reason not in error_groups:
                                error_groups[clean_reason] = []
                            
                            error_groups[clean_reason].append({
                                "plan_id": plan_id,
                                "category": item.get("category", plan.get("category", "")),
                                "case_name": item.get("case_name", ""),
                                "exec_index": item.get("exec_index", 0),
                                "start_time": item.get("start_time", ""),
                                "reason": reason,
                            })
                        except Exception:
                            continue
            except Exception:
                continue
        
        # 分析单任务中的失败
        for task_id, task in tasks_store.items():
            if task.get("status") != "failed" or task.get("plan_id"):
                continue
            
            total_failures += 1
            reason = task.get("error_message", "未知错误")
            clean_reason = reason[:60] if len(reason) > 60 else reason
            
            if clean_reason not in error_groups:
                error_groups[clean_reason] = []
            
            error_groups[clean_reason].append({
                "plan_id": None,
                "category": "单任务",
                "case_name": task.get("task_name", task_id),
                "exec_index": 0,
                "start_time": task.get("created_at", ""),
                "reason": reason,
            })
        
        # 聚合统计
        aggregated = []
        for reason, occurrences in sorted(error_groups.items(), key=lambda x: len(x[1]), reverse=True):
            aggregated.append({
                "reason": reason,
                "count": len(occurrences),
                "percentage": round(len(occurrences) / total_failures * 100, 1) if total_failures > 0 else 0,
                "occurrences": sorted(occurrences, key=lambda o: o.get("start_time", ""), reverse=True)[:10],
            })
        
        logger.info(f"错误聚合完成，总失败数：{total_failures}，错误类型：{len(aggregated)}")
        return {
            "total_failures": total_failures,
            "error_groups": len(aggregated),
            "errors": aggregated,
        }
    
    def get_analytics_overview(self, plans_store: dict, tasks_store: dict) -> dict:
        """获取分析概览"""
        logger.info("开始分析概览")
        
        total_tasks = len(tasks_store)
        completed_tasks = sum(1 for t in tasks_store.values() if t.get("status") == "completed")
        failed_tasks = sum(1 for t in tasks_store.values() if t.get("status") in ("cancelled", "failed"))
        
        total_plans = len(plans_store)
        total_cases_executed = 0
        total_pass = 0
        total_fail = 0
        all_durations = []
        
        # 统计用例执行情况
        for plan in plans_store.values():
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
                            total_cases_executed += 1
                            
                            if item.get("status") == "PASS":
                                total_pass += 1
                            elif item.get("status") == "FAIL":
                                total_fail += 1
                            
                            dur = item.get("duration_seconds", 0)
                            if dur and dur > 0:
                                all_durations.append(dur)
                        except Exception:
                            continue
            except Exception:
                continue
        
        pass_rate = round(total_pass / total_cases_executed * 100, 1) if total_cases_executed > 0 else 0
        avg_duration = round(sum(all_durations) / len(all_durations), 1) if all_durations else 0
        
        logger.info(f"分析概览完成，总任务：{total_tasks}，总用例：{total_cases_executed}")
        return {
            "total_tasks": total_tasks,
            "completed_tasks": completed_tasks,
            "failed_tasks": failed_tasks,
            "total_plans": total_plans,
            "total_cases_executed": total_cases_executed,
            "total_pass": total_pass,
            "total_fail": total_fail,
            "pass_rate": pass_rate,
            "avg_duration": avg_duration,
        }