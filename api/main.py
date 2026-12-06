"""
FastAPI application factory with lifespan context manager.
"""

import logging
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path

import numpy as np
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from api.settings import get_settings
from api.utils.errors import APIException, ErrorResponse, ErrorDetail
from api.services.pipeline_service import get_pipeline_service
from api.services.run_store import RunStore
from api.services.job_manager import JobManager

logger = logging.getLogger(__name__)

# Startup state
_startup_time: float = 0.0
_service = None
_run_store: RunStore | None = None
_job_manager: JobManager | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager: startup and shutdown."""
    global _startup_time, _service

    # Startup
    _startup_time = time.time()
    settings = get_settings()

    logger.info("=" * 80)
    logger.info("FastAPI Backend Startup")
    logger.info("=" * 80)

    try:
        # Initialize pipeline service (loads config, builds matrices, detects backends)
        _service = get_pipeline_service(
            config_path=settings.config_path,
            models_dir=str(settings.models_dir),
            device=settings.device,
        )

        # Initialize run store and job manager
        _run_store = RunStore(Path(settings.cache_dir).parent / "runs.db")
        _job_manager = JobManager()
        _job_manager.mark_stale_running_failed()

        # Store in app state for access in routes
        app.state.pipeline_service = _service
        app.state.settings = settings
        app.state.startup_time = _startup_time
        app.state.run_store = _run_store
        app.state.job_manager = _job_manager

        logger.info(f"Config loaded from: {settings.config_path}")
        logger.info(f"Models directory: {settings.models_dir}")
        logger.info(f"Results directory: {settings.results_dir}")
        logger.info(f"Centroid backend: {_service.centroid_backend}")
        logger.info(f"Models loaded: {_service.models_loaded}")
        logger.info(f"Device: {settings.device}")
        logger.info(f"CORS origins: {settings.cors_origins}")
        logger.info("=" * 80)

    except Exception as e:
        logger.error(f"Startup failed: {e}", exc_info=True)
        sys.exit(1)

    yield

    # Shutdown
    logger.info("Shutting down FastAPI backend")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""

    app = FastAPI(
        title="shwfs-ao-pipeline API",
        description="Backend for BAH2026 Adaptive Optics Pipeline",
        version="0.1.0",
        lifespan=lifespan,
    )

    settings = get_settings()

    # CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Gzip compression middleware
    app.add_middleware(GZipMiddleware, minimum_size=1000)

    # Custom exception handler
    @app.exception_handler(APIException)
    async def api_exception_handler(request: Request, exc: APIException):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "detail": exc.detail,
                }
            },
        )

    # Request ID and logging middleware
    @app.middleware("http")
    async def add_request_logging(request: Request, call_next):
        import uuid
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id

        start_time = time.time()
        response = await call_next(request)
        duration_ms = (time.time() - start_time) * 1000

        logger.info(
            f"{request.method} {request.url.path} {response.status_code} ({duration_ms:.1f}ms) [request_id={request_id}]"
        )
        return response

    # Include routers
    from api.routers import (
        health,
        config,
        simulate,
        reconstruct,
        estimate,
        actuators,
        latency,
        benchmark,
        runs,
        jobs,
        about,
        criteria,
        closedloop,
    )

    app.include_router(health.router, prefix="/api", tags=["health"])
    app.include_router(config.router, prefix="/api", tags=["config"])
    app.include_router(simulate.router, prefix="/api", tags=["simulate"])
    app.include_router(reconstruct.router, prefix="/api", tags=["reconstruct"])
    app.include_router(estimate.router, prefix="/api", tags=["estimate"])
    app.include_router(actuators.router, prefix="/api", tags=["actuators"])
    app.include_router(latency.router, prefix="/api", tags=["latency"])
    app.include_router(benchmark.router, prefix="/api", tags=["benchmark"])
    app.include_router(runs.router, prefix="/api", tags=["runs"])
    app.include_router(jobs.router, prefix="/api", tags=["jobs"])
    app.include_router(about.router, prefix="/api", tags=["about"])
    app.include_router(criteria.router, prefix="/api", tags=["criteria"])
    app.include_router(closedloop.router, prefix="/api", tags=["closed-loop"])

    # Root endpoint
    @app.get("/")
    async def root():
        return {
            "app": "shwfs-ao-pipeline API",
            "version": "0.1.0",
            "docs": "/docs",
            "health": "/api/health",
        }

    return app


if __name__ == "__main__":
    import uvicorn

    app = create_app()
    uvicorn.run(app, host="0.0.0.0", port=8000, workers=1)
