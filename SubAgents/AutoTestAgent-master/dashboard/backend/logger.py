import logging
import logging.handlers
import sys
import uuid
from contextvars import ContextVar
from pathlib import Path
from typing import Optional


def _ensure_utf8_stdio():
    """将 stdout/stderr 重新配置为 UTF-8 编码，避免 Windows 下 GBK 导致中文乱码。"""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8")
            except Exception:
                pass


_ensure_utf8_stdio()

request_id_var: ContextVar[Optional[str]] = ContextVar("request_id", default=None)

LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)

TEXT_FORMAT = "%(asctime)s [%(levelname)s] %(name)s [%(request_id)s] - %(message)s"
DETAILED_FORMAT = "%(asctime)s [%(levelname)s] %(name)s [%(request_id)s] [%(filename)s:%(lineno)d] - %(message)s"

MAX_BYTES = 10 * 1024 * 1024
BACKUP_COUNT = 5


class RequestIdFilter(logging.Filter):
    def filter(self, record):
        record.request_id = request_id_var.get(None) or "-"
        return True


class RequestIdFormatter(logging.Formatter):
    def __init__(self, fmt: str):
        super().__init__(fmt)

    def format(self, record):
        if not hasattr(record, "request_id"):
            record.request_id = request_id_var.get(None) or "-"
        return super().format(record)


def configure_logger(console_level: str = "INFO", log_file: Optional[str] = None):
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)

    for handler in root.handlers[:]:
        root.removeHandler(handler)

    req_filter = RequestIdFilter()

    console_fmt = RequestIdFormatter(TEXT_FORMAT)
    console_handler = logging.StreamHandler()
    console_handler.setLevel(getattr(logging, console_level, logging.INFO))
    console_handler.setFormatter(console_fmt)
    console_handler.addFilter(req_filter)
    root.addHandler(console_handler)

    server_log = LOG_DIR / "webui-backend.log"
    file_fmt = RequestIdFormatter(DETAILED_FORMAT)
    file_handler = logging.handlers.RotatingFileHandler(
        server_log, maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT, encoding="utf-8"
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(file_fmt)
    file_handler.addFilter(req_filter)
    root.addHandler(file_handler)

    # 将 handler 同时绑定到 webui logger，防止 uvicorn dictConfig 移除 root handler 后日志丢失
    webui_logger = logging.getLogger("webui")
    webui_logger.setLevel(logging.DEBUG)
    webui_logger.addHandler(console_handler)
    webui_logger.addHandler(file_handler)
    webui_logger.propagate = False

    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        extra_handler = logging.handlers.RotatingFileHandler(
            log_file, maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT, encoding="utf-8"
        )
        extra_handler.setLevel(logging.DEBUG)
        extra_handler.setFormatter(file_fmt)
        extra_handler.addFilter(req_filter)
        root.addHandler(extra_handler)
        webui_logger.addHandler(extra_handler)


def get_task_logger(task_id: str, log_dir: str, filename: str = "agent.log") -> logging.Logger:
    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)
    log_file = log_path / filename

    task_logger = logging.getLogger(f"webui.task.{task_id}")

    for handler in task_logger.handlers[:]:
        if isinstance(handler, logging.handlers.RotatingFileHandler):
            task_logger.removeHandler(handler)

    file_fmt = RequestIdFormatter(DETAILED_FORMAT)
    handler = logging.handlers.RotatingFileHandler(
        log_file, maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT, encoding="utf-8"
    )
    handler.setLevel(logging.DEBUG)
    handler.setFormatter(file_fmt)
    handler.addFilter(RequestIdFilter())
    task_logger.addHandler(handler)

    return task_logger


def generate_request_id() -> str:
    return uuid.uuid4().hex[:8]


logger = logging.getLogger("webui")
configure_logger()
