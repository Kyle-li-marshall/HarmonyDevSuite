"""API call recorder with SQLite storage."""

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional, Any, Dict

try:
    import aiosqlite
    AIOSQLITE_AVAILABLE = True
except ImportError:
    AIOSQLITE_AVAILABLE = False

from AutoTest.logger import logger


class APIRecorder:
    """Records LLM API calls to SQLite database."""
    
    def __init__(self, db_path: str, max_records: int = 10000):
        self.db_path = db_path
        self.max_records = max_records
        self._initialized = False
    
    async def init_db(self):
        """Initialize database schema (async)."""
        if not AIOSQLITE_AVAILABLE:
            logger.warning("aiosqlite not available, async recording disabled")
            return
        
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS api_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT,
                    step_number INTEGER,
                    timestamp TEXT NOT NULL,
                    model TEXT NOT NULL,
                    source TEXT NOT NULL,
                    is_stream INTEGER NOT NULL,
                    request_params TEXT NOT NULL,
                    response_data TEXT NOT NULL,
                    duration_ms INTEGER NOT NULL,
                    prompt_tokens INTEGER,
                    completion_tokens INTEGER,
                    total_tokens INTEGER,
                    error TEXT,
                    stream_complete INTEGER
                )
            """)
            
            # 迁移：为已存在的表添加 step_number 列
            try:
                await db.execute("ALTER TABLE api_records ADD COLUMN step_number INTEGER")
                logger.info("Migration: added step_number column")
            except Exception as e:
                if "duplicate column" not in str(e).lower():
                    logger.warning(f"Migration warning: {e}")
            
            await db.execute("CREATE INDEX IF NOT EXISTS idx_run_id ON api_records(run_id)")
            await db.execute("CREATE INDEX IF NOT EXISTS idx_model_timestamp ON api_records(model, timestamp)")
            await db.execute("CREATE INDEX IF NOT EXISTS idx_source ON api_records(source)")
            await db.execute("CREATE INDEX IF NOT EXISTS idx_run_step ON api_records(run_id, step_number)")
            
            await db.commit()
        
        self._initialized = True
        logger.info(f"API recorder initialized: {self.db_path}")
    
    def init_db_sync(self):
        """Initialize database schema (sync)."""
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS api_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT,
                    step_number INTEGER,
                    timestamp TEXT NOT NULL,
                    model TEXT NOT NULL,
                    source TEXT NOT NULL,
                    is_stream INTEGER NOT NULL,
                    request_params TEXT NOT NULL,
                    response_data TEXT NOT NULL,
                    duration_ms INTEGER NOT NULL,
                    prompt_tokens INTEGER,
                    completion_tokens INTEGER,
                    total_tokens INTEGER,
                    error TEXT,
                    stream_complete INTEGER
                )
            """)
            
            # 迁移：为已存在的表添加 step_number 列
            try:
                conn.execute("ALTER TABLE api_records ADD COLUMN step_number INTEGER")
                logger.info("Migration: added step_number column (sync)")
            except Exception as e:
                if "duplicate column" not in str(e).lower():
                    logger.warning(f"Migration warning (sync): {e}")
            
            conn.execute("CREATE INDEX IF NOT EXISTS idx_run_id ON api_records(run_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_model_timestamp ON api_records(model, timestamp)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_source ON api_records(source)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_run_step ON api_records(run_id, step_number)")
            
            conn.commit()
        finally:
            conn.close()
        
        self._initialized = True
        logger.info(f"API recorder initialized (sync): {self.db_path}")
    
    async def record(
        self,
        source: str,
        model: str,
        request_params: Dict[str, Any],
        response_data: Dict[str, Any],
        duration_ms: int,
        is_stream: bool,
        run_id: Optional[str] = None,
        step_number: Optional[int] = None,
        prompt_tokens: Optional[int] = None,
        completion_tokens: Optional[int] = None,
        total_tokens: Optional[int] = None,
        error: Optional[str] = None,
        stream_complete: bool = True,
    ) -> Optional[int]:
        """Record an API call (async)."""
        if not self._initialized:
            await self.init_db()
        
        try:
            async with aiosqlite.connect(self.db_path) as db:
                cursor = await db.execute(
                    """
                    INSERT INTO api_records (
                        run_id, step_number, timestamp, model, source, is_stream,
                        request_params, response_data, duration_ms,
                        prompt_tokens, completion_tokens, total_tokens,
                        error, stream_complete
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        step_number,
                        datetime.now().isoformat(),
                        model,
                        source,
                        1 if is_stream else 0,
                        json.dumps(request_params, ensure_ascii=False),
                        json.dumps(response_data, ensure_ascii=False),
                        duration_ms,
                        prompt_tokens,
                        completion_tokens,
                        total_tokens,
                        error,
                        1 if stream_complete else 0,
                    )
                )
                
                await db.commit()
                record_id = cursor.lastrowid
                
                await self._cleanup_old_records(db)
                
                return record_id
        except Exception as e:
            logger.warning(f"Failed to record API call: {e}")
            return None
    
    def record_sync(
        self,
        source: str,
        model: str,
        request_params: Dict[str, Any],
        response_data: Dict[str, Any],
        duration_ms: int,
        is_stream: bool,
        run_id: Optional[str] = None,
        step_number: Optional[int] = None,
        prompt_tokens: Optional[int] = None,
        completion_tokens: Optional[int] = None,
        total_tokens: Optional[int] = None,
        error: Optional[str] = None,
        stream_complete: bool = True,
    ) -> Optional[int]:
        """Record an API call (sync)."""
        if not self._initialized:
            self.init_db_sync()
        
        try:
            conn = sqlite3.connect(self.db_path)
            try:
                cursor = conn.execute(
                    """
                    INSERT INTO api_records (
                        run_id, step_number, timestamp, model, source, is_stream,
                        request_params, response_data, duration_ms,
                        prompt_tokens, completion_tokens, total_tokens,
                        error, stream_complete
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        step_number,
                        datetime.now().isoformat(),
                        model,
                        source,
                        1 if is_stream else 0,
                        json.dumps(request_params, ensure_ascii=False),
                        json.dumps(response_data, ensure_ascii=False),
                        duration_ms,
                        prompt_tokens,
                        completion_tokens,
                        total_tokens,
                        error,
                        1 if stream_complete else 0,
                    )
                )
                
                conn.commit()
                record_id = cursor.lastrowid
                
                self._cleanup_old_records_sync(conn)
                
                return record_id
            finally:
                conn.close()
        except Exception as e:
            logger.warning(f"Failed to record API call (sync): {e}")
            return None
    
    async def _cleanup_old_records(self, db):
        """Remove oldest records if exceeding max_records."""
        cursor = await db.execute("SELECT COUNT(*) FROM api_records")
        count = (await cursor.fetchone())[0]
        
        if count > self.max_records:
            delete_count = count - self.max_records
            await db.execute(
                "DELETE FROM api_records WHERE id IN (SELECT id FROM api_records ORDER BY id ASC LIMIT ?)",
                (delete_count,)
            )
            await db.commit()
            logger.debug(f"Cleaned up {delete_count} old API records")
    
    def _cleanup_old_records_sync(self, conn):
        """Remove oldest records if exceeding max_records (sync)."""
        cursor = conn.execute("SELECT COUNT(*) FROM api_records")
        count = cursor.fetchone()[0]
        
        if count > self.max_records:
            delete_count = count - self.max_records
            conn.execute(
                "DELETE FROM api_records WHERE id IN (SELECT id FROM api_records ORDER BY id ASC LIMIT ?)",
                (delete_count,)
            )
            conn.commit()
            logger.debug(f"Cleaned up {delete_count} old API records (sync)")
    
    async def get_records(
        self,
        source: Optional[str] = None,
        run_id: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Dict[str, Any]]:
        """Query recorded API calls."""
        if not self._initialized:
            await self.init_db()
        
        query = "SELECT * FROM api_records WHERE 1=1"
        params = []
        
        if source:
            query += " AND source = ?"
            params.append(source)
        
        if run_id:
            query += " AND run_id = ?"
            params.append(run_id)
        
        query += " ORDER BY id DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(query, params)
            rows = await cursor.fetchall()
            
            return [dict(row) for row in rows]
    
    def get_records_sync(
        self,
        source: Optional[str] = None,
        run_id: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Dict[str, Any]]:
        """Query recorded API calls (sync)."""
        if not self._initialized:
            self.init_db_sync()
        
        query = "SELECT * FROM api_records WHERE 1=1"
        params = []
        
        if source:
            query += " AND source = ?"
            params.append(source)
        
        if run_id:
            query += " AND run_id = ?"
            params.append(run_id)
        
        query += " ORDER BY id DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        
        conn = sqlite3.connect(self.db_path)
        try:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(query, params)
            rows = cursor.fetchall()
            
            return [dict(row) for row in rows]
        finally:
            conn.close()
