# Multi-stage production image for the shwfs-ao-pipeline API.
# Stage 1: builder — compiles the C centroid extension and installs deps.
# Stage 2: runtime — slim image, non-root user, single uvicorn worker.

# ---------------------------------------------------------------------------
# Builder stage
# ---------------------------------------------------------------------------
FROM python:3.11-slim AS builder

WORKDIR /app

# System deps for building the C extension and CPU-only torch.
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    gcc \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
COPY requirements-api.txt ./

# Virtualenv for isolated, relocatable installs.
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir \
       --index-url https://download.pytorch.org/whl/cpu \
       torch torchvision \
    && pip install --no-cache-dir -r requirements.txt -r requirements-api.txt

# Compile the C centroiding extension for Linux (NOT editable install).
COPY c_ext/ ./c_ext/
WORKDIR /app/c_ext
RUN pip install --no-cache-dir . \
    && python -c "import centroid_cog; print('C extension import OK')"

# ---------------------------------------------------------------------------
# Runtime stage
# ---------------------------------------------------------------------------
FROM python:3.11-slim

WORKDIR /app

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# Non-root user for the runtime.
RUN groupadd -r appuser && useradd -r -g appuser -d /app -s /sbin/nologin appuser

# Copy installed packages and the compiled extension from the builder.
COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /app/c_ext/centroid_cog*.so /app/c_ext/

# Application source (models/, data/, results/ come in as volumes at runtime).
COPY api/ ./api/
COPY sim/ ./sim/
COPY reconstruction/ ./reconstruction/
COPY control/ ./control/
COPY actuator/ ./actuator/
COPY temporal/ ./temporal/
COPY profiling/ ./profiling/
COPY viz/ ./viz/
COPY pipeline.py ./
COPY config.yaml ./

RUN mkdir -p models results data/uploads results/api_cache \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

# Single uvicorn worker; factory-based app creation.
CMD ["python", "-m", "uvicorn", "api.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]

# Health check via Python urllib (no curl dependency).
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"
