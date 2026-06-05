"""API 录制记录服务"""

import json
import sqlite3
from pathlib import Path
from typing import Optional, List, Dict, Any

from constants import TASKS_DIR
from logger import logger
from models.api_record_models import ApiRecordSummary, ApiRecordDetail


class ApiRecordService:
    """查询 API 录制记录"""

    def find_db_path(self, task_id: str, exec_index: int) -> Optional[Path]:
        """
        查找指定任务/用例的 api_records.db 文件路径

        目录结构：
        tasks/{task_id}/
          {exec_index}_{case_name}/
            {date}/
              {time}/
                api_records.db
        """
        task_dir = TASKS_DIR / task_id
        if not task_dir.exists():
            return None

        # 查找用例目录：{exec_index}_{case_name}
        case_dir = None
        for d in sorted(task_dir.iterdir()):
            if d.is_dir():
                prefix = d.name.split("_")[0]
                if prefix.isdigit() and int(prefix) == exec_index:
                    case_dir = d
                    break

        if not case_dir:
            return None

        # 在用例目录中递归查找 api_records.db
        db_files = list(case_dir.rglob("api_records.db"))
        if not db_files:
            return None

        # 返回最新的（按修改时间）
        return max(db_files, key=lambda f: f.stat().st_mtime)

    def list_records(
        self,
        task_id: str,
        exec_index: int,
        page: int = 1,
        page_size: int = 20,
        step_number: Optional[int] = None,
    ) -> Dict[str, Any]:
        """查询 API 录制记录列表"""
        db_path = self.find_db_path(task_id, exec_index)
        if not db_path:
            return {"records": [], "total": 0}

        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        try:
            # 构建查询
            where_clauses = []
            params = []

            if step_number is not None:
                where_clauses.append("step_number = ?")
                params.append(step_number)

            where_sql = " AND ".join(where_clauses) if where_clauses else "1=1"

            # 查询总数
            count_sql = f"SELECT COUNT(*) FROM api_records WHERE {where_sql}"
            total = conn.execute(count_sql, params).fetchone()[0]

            # 查询分页数据
            offset = (page - 1) * page_size
            query_sql = f"""
                SELECT id, run_id, step_number, timestamp, model, source,
                       is_stream, duration_ms, prompt_tokens, completion_tokens,
                       total_tokens, error,
                       substr(request_params, 1, 100) as request_preview,
                       substr(response_data, 1, 100) as response_preview,
                       json_extract(response_data, '$._truncated') as response_truncated
                FROM api_records
                WHERE {where_sql}
                ORDER BY id ASC
                LIMIT ? OFFSET ?
            """
            rows = conn.execute(query_sql, params + [page_size, offset]).fetchall()

            records = []
            for row in rows:
                row_dict = dict(row)
                response_truncated = bool(row_dict.get("response_truncated"))

                records.append(ApiRecordSummary(
                    id=row_dict["id"],
                    run_id=row_dict["run_id"],
                    step_number=row_dict["step_number"],
                    timestamp=row_dict["timestamp"],
                    model=row_dict["model"],
                    source=row_dict["source"],
                    is_stream=bool(row_dict["is_stream"]),
                    duration_ms=row_dict["duration_ms"],
                    prompt_tokens=row_dict["prompt_tokens"],
                    completion_tokens=row_dict["completion_tokens"],
                    total_tokens=row_dict["total_tokens"],
                    error=row_dict["error"],
                    response_truncated=response_truncated,
                    request_preview=row_dict["request_preview"] or "",
                    response_preview=row_dict["response_preview"] or "",
                ))

            return {
                "records": [r.model_dump() for r in records],
                "total": total,
                "page": page,
                "page_size": page_size,
            }
        finally:
            conn.close()

    def get_record_detail(
        self,
        task_id: str,
        exec_index: int,
        record_id: int,
    ) -> Optional[ApiRecordDetail]:
        """获取单条 API 录制记录的完整详情"""
        db_path = self.find_db_path(task_id, exec_index)
        if not db_path:
            return None

        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        try:
            row = conn.execute(
                "SELECT * FROM api_records WHERE id = ?",
                (record_id,)
            ).fetchone()

            if not row:
                return None

            row_dict = dict(row)

            # 解析 JSON 字段
            request_params = {}
            response_data = {}
            try:
                request_params = json.loads(row_dict["request_params"])
            except Exception:
                pass
            try:
                response_data = json.loads(row_dict["response_data"])
            except Exception:
                pass

            response_truncated = response_data.get("_truncated", False) if isinstance(response_data, dict) else False

            return ApiRecordDetail(
                id=row_dict["id"],
                run_id=row_dict["run_id"],
                step_number=row_dict["step_number"],
                timestamp=row_dict["timestamp"],
                model=row_dict["model"],
                source=row_dict["source"],
                is_stream=bool(row_dict["is_stream"]),
                duration_ms=row_dict["duration_ms"],
                prompt_tokens=row_dict["prompt_tokens"],
                completion_tokens=row_dict["completion_tokens"],
                total_tokens=row_dict["total_tokens"],
                error=row_dict["error"],
                response_truncated=response_truncated,
                request_params=request_params,
                response_data=response_data,
            )
        finally:
            conn.close()
