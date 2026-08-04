import json
import logging
import threading
import time
import uuid
from contextvars import ContextVar

request_id: ContextVar[str] = ContextVar("request_id", default="")

# Loggers whose output is too noisy (or would recurse through the DB) to persist.
_SKIP_LOG_PREFIXES = (
    "sqlalchemy",
    "httpx",
    "httpcore",
    "urllib3",
    "uvicorn.access",
    "api",  # per-request "request completed" info logs
    "app.core.events",
)
_reentry = threading.local()


class SystemLogHandler(logging.Handler):
    """Persist WARNING+ log records to the ``system_logs`` table.

    Guards against re-entrancy (a DB error while writing a log must not loop)
    and never raises out of ``emit``.
    """

    def emit(self, record: logging.LogRecord) -> None:
        if getattr(_reentry, "active", False):
            return
        if any(record.name == p or record.name.startswith(p + ".") for p in _SKIP_LOG_PREFIXES):
            return
        _reentry.active = True
        try:
            from app.core.events import log_event

            level = "error" if record.levelno >= logging.ERROR else "warning"
            log_event(level, record.name, record.getMessage())
        except Exception:  # noqa: BLE001 - logging must never break the app
            pass
        finally:
            _reentry.active = False


def install_db_log_handler(level: int = logging.WARNING) -> None:
    """Attach the DB log handler to the root logger (idempotent)."""
    root = logging.getLogger()
    if any(isinstance(h, SystemLogHandler) for h in root.handlers):
        return
    handler = SystemLogHandler()
    handler.setLevel(level)
    root.addHandler(handler)


class JSONFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        log_entry = {
            "timestamp": self.formatTime(record, self.datefmt),
            "level": record.levelname,
            "name": record.name,
            "message": record.getMessage(),
            "request_id": request_id.get(),
        }
        if record.exc_info and record.exc_info[0]:
            log_entry["exception"] = self.formatException(record.exc_info)
        if hasattr(record, "extra"):
            log_entry.update(record.extra)
        return json.dumps(log_entry, default=str)


def setup_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JSONFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(getattr(logging, level.upper(), logging.INFO))

    for lib in ["uvicorn", "uvicorn.access", "uvicorn.error", "sqlalchemy.engine"]:
        logging.getLogger(lib).handlers = [handler]


class RequestIDMiddleware:
    def __init__(self, app, correlation_header: str = "X-Request-ID"):
        self.app = app
        self.correlation_header = correlation_header

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        rid = headers.get(self.correlation_header.lower().encode()) or str(uuid.uuid4())[:8]
        if isinstance(rid, bytes):
            rid = rid.decode()
        request_id.set(rid)

        async def send_with_header(message):
            if message["type"] == "http.response.start":
                headers = message.get("headers", [])
                headers.append((self.correlation_header.lower().encode(), rid.encode()))
                message["headers"] = headers
            await send(message)

        start = time.time()
        try:
            await self.app(scope, receive, send_with_header)
        finally:
            duration = time.time() - start
            logger = logging.getLogger("api")
            logger.info(
                "request completed",
                extra={"duration_ms": round(duration * 1000, 1)},
            )
