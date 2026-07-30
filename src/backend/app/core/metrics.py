import time

from fastapi import Request, Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from starlette.middleware.base import BaseHTTPMiddleware

registry = CollectorRegistry()

http_requests_total = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["method", "path", "status"],
    registry=registry,
)

http_request_duration = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration",
    ["method", "path"],
    buckets=[0.01, 0.05, 0.1, 0.5, 1, 2, 5, 10],
    registry=registry,
)

pipeline_runs_total = Counter(
    "pipeline_runs_total",
    "Total ETL pipeline runs",
    ["pipeline", "status"],
    registry=registry,
)

active_connections = Gauge(
    "active_connections",
    "Number of active connections",
    registry=registry,
)

ml_predictions_total = Counter(
    "ml_predictions_total",
    "Total ML predictions",
    ["model_name", "prediction_type"],
    registry=registry,
)

feature_store_size = Gauge(
    "feature_store_size",
    "Number of records in feature store",
    registry=registry,
)


class MetricsMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        method = request.method
        path = request.url.path

        start = time.time()
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        except Exception:
            status = 500
            raise
        finally:
            duration = time.time() - start
            http_requests_total.labels(method=method, path=path, status=status).inc()
            http_request_duration.labels(method=method, path=path).observe(duration)


def metrics_endpoint(request: Request) -> Response:
    return Response(content=generate_latest(registry), media_type=CONTENT_TYPE_LATEST)
