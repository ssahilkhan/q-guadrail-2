# syntax=docker/dockerfile:1

# Build stage: compile/install runtime dependencies and the package wheel.
# Keep the compiler toolchain out of the final image.
FROM python:3.12-slim AS builder

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /build

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    && rm -rf /var/lib/apt/lists/*

RUN python -m venv /opt/venv

COPY requirements-runtime.txt .
RUN /opt/venv/bin/pip install --upgrade pip && \
    /opt/venv/bin/pip install -r requirements-runtime.txt

COPY pyproject.toml .
COPY README.md .
COPY src/ src/
RUN /opt/venv/bin/pip install --no-deps .

# Runtime stage: no compilers, no test/quality tooling.
FROM python:3.12-slim AS runtime

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv

RUN useradd --create-home --shell /bin/bash appuser \
    && mkdir -p /app/data/logs /app/artifacts /app/reports \
    && chown -R appuser:appuser /app

USER appuser

# Readiness fails with 503 while MongoDB is unavailable, so the orchestrator
# does not route traffic to a process that cannot serve requests.
HEALTHCHECK --interval=30s --timeout=20s --start-period=15s --retries=3 \
    CMD python -c "import os, httpx; httpx.get('http://localhost:' + os.getenv('PORT', '8000') + '/api/v1/health/ready', timeout=15.0).raise_for_status()"

EXPOSE 8000

# Single worker is intentional: rate limits, metrics and job state are
# process-local until they are externalized to shared storage.
CMD ["sh", "-c", "uvicorn q_guardian.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-proxy-headers"]
