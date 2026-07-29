import json
import logging
import time
import uuid
from contextvars import ContextVar

request_id: ContextVar[str] = ContextVar("request_id", default="")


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
        rid = (
            headers.get(self.correlation_header.lower().encode())
            or str(uuid.uuid4())[:8]
        )
        if isinstance(rid, bytes):
            rid = rid.decode()
        request_id.set(rid)

        from fastapi.responses import JSONResponse

        async def send_with_header(message):
            if message["type"] == "http.response.start":
                headers = message.get("headers", [])
                headers.append(
                    (self.correlation_header.lower().encode(), rid.encode())
                )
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
