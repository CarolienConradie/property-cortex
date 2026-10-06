# Build the dependency layer from pyproject alone, so a source change does not
# reinstall GDAL and LightGBM. The package itself is installed after the source
# arrives: setuptools resolves `where = ["src/backend"]` at install time, and
# running `pip install -e .` before COPY left it with nothing to find.
FROM python:3.12-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    gdal-bin \
    libgdal-dev \
    gcc \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY pyproject.toml ./
COPY src/backend/ ./
# Runtime dependencies only. This used to install ".[dev]", which put pytest,
# ruff, pre-commit and factory-boy into the production image — tens of
# megabytes and a wider attack surface, for tools nothing in the image runs.
RUN pip install --no-cache-dir -e "."

# uvicorn does not need root, and a container process that does not need root
# should not have it.
RUN useradd --create-home --uid 10001 app \
    && chown -R app:app /app
USER app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS http://localhost:8000/health || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]
