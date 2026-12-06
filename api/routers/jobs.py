"""
Job manager API (Phase 4b).

POST /api/benchmark/run   - run `make eval` as a subprocess on a temp config
                            writing results to results/api_runs/<job_id>/
POST /api/jobs/{id}/promote - copy new results into results/ after backup
GET /api/jobs             - list jobs
GET /api/jobs/{id}        - status, progress, log_tail, result_link
POST /api/jobs/{id}/cancel - terminate the subprocess tree
"""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse

from api.services.job_manager import Job, JobManager
from api.utils.rate_limit import BENCHMARK_LIMITER

logger = logging.getLogger(__name__)

router = APIRouter()

# Where eval jobs write results by default (never the headline results/ dir).
API_RUNS_DIR = Path("results/api_runs")
PROMOTE_CONFIRM = "OVERWRITE_RESULTS"


def _get_job_manager(request: Request) -> JobManager:
    return request.app.state.job_manager


def _read_makefile_eval() -> str:
    """Read the Makefile and report what `make eval` executes."""
    makefile = Path("Makefile")
    if not makefile.exists():
        return "Makefile not found"
    for line in makefile.read_text().splitlines():
        if line.startswith("eval:"):
            # Return the recipe line(s) following `eval:` until next blank/target
            lines = makefile.read_text().splitlines()
            idx = lines.index(line)
            recipe = []
            for ln in lines[idx + 1 :]:
                if ln.startswith("\t") or ln.startswith("    "):
                    recipe.append(ln.strip())
                else:
                    break
            return " && ".join(recipe) if recipe else "no recipe"
    return "eval target not found"


def _discover_eval_command() -> list[str]:
    """
    Read Makefile eval target and pipeline.py to determine the actual command.
    Returns the base command as a list: [python, pipeline.py, --config, <cfg>, --mode, <mode>]
    """
    makefile_eval = _read_makefile_eval()
    # Default fallback
    cmd = ["python", "pipeline.py", "--config", "config.yaml", "--mode", "eval"]
    # Parse mode out of the eval recipe if present
    if "eval" in makefile_eval.lower():
        # Look for --mode X
        import re
        m = re.search(r"--mode\s+(\S+)", makefile_eval)
        if m:
            cmd[-1] = m.group(1)
        m2 = re.search(r"--config\s+(\S+)", makefile_eval)
        if m2:
            cmd[3] = m2.group(1)
    return cmd


def _get_effective_results_dir(request: Request) -> Path:
    pipeline = request.app.state.pipeline_service
    return Path(pipeline.config["paths"]["results_dir"])


@router.post("/benchmark/run")
async def benchmark_run(request: Request) -> dict[str, Any]:
    """
    Run `make eval` as a subprocess on a TEMP copy of config.yaml where
    paths.results_dir = results/api_runs/<job_id>/.

    NEVER writes into the headline results/ directory by default, because
    overwriting it during judging would change the numbers on screen.
    """
    # Rate limit
    if not BENCHMARK_LIMITER.allow():
        return JSONResponse(
            status_code=429,
            content={
                "error": {
                    "code": "rate_limited",
                    "message": "Too many requests to /api/benchmark/run",
                    "detail": "Try again in 30 seconds.",
                }
            },
        )

    job_manager = _get_job_manager(request)
    pipeline = request.app.state.pipeline_service
    settings = request.app.state.settings

    job_id = str(uuid.uuid4())
    job_results_dir = API_RUNS_DIR / job_id
    job_results_dir.mkdir(parents=True, exist_ok=True)

    # Build temp config with results_dir pointed at the job's run dir
    temp_config = dict(pipeline.config)
    temp_config["paths"] = dict(pipeline.config.get("paths", {}))
    temp_config["paths"]["results_dir"] = str(job_results_dir)

    tmp_dir = Path(tempfile.mkdtemp(prefix=f"api_job_{job_id}_"))
    tmp_config_path = tmp_dir / "config.yaml"
    import yaml

    tmp_config_path.write_text(yaml.safe_dump(temp_config, sort_keys=False))

    # Discover the eval command from Makefile/pipeline.py
    base_cmd = _discover_eval_command()
    # Override config path to our temp config
    cmd = list(base_cmd)
    # Replace --config <old> with --config <tmp>
    for i, part in enumerate(cmd):
        if part == "--config" and i + 1 < len(cmd):
            cmd[i + 1] = str(tmp_config_path)

    env = dict(__import__("os").environ)
    env["PYTHONUNBUFFERED"] = "1"

    job = Job(
        id=job_id,
        type="benchmark_run",
        command=cmd,
        cwd=str(Path.cwd()),
        env=env,
        timeout_s=3600.0,
    )
    job_manager.enqueue(job)

    return {
        "job_id": job_id,
        "state": job.state.value,
        "message": (
            "Benchmark job queued. `make eval` runs on a temp config writing to "
            f"results/api_runs/{job_id}/. Use POST /api/jobs/{job_id}/promote "
            "to overwrite results/ after backup."
        ),
        "make_eval": _read_makefile_eval(),
        "command": " ".join(cmd),
        "results_dir": str(job_results_dir),
    }


@router.post("/jobs/{job_id}/promote")
async def promote_job(request: Request, job_id: str) -> dict[str, Any]:
    """
    Promote a finished benchmark job's results into the headline results/ dir.

    Body: { confirm: "OVERWRITE_RESULTS" }
    Without the confirm string -> 422.
    First copies current results/ files to results/_backup_<timestamp>/,
    then copies the new ones.
    """
    job_manager = _get_job_manager(request)
    job = job_manager.get_job(job_id)
    if job is None:
        from api.utils.errors import NotFoundError

        raise NotFoundError("job", job_id)

    body = await request.json()
    if body.get("confirm") != PROMOTE_CONFIRM:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "error": "confirmation required",
                "message": f'Body must include confirm: "{PROMOTE_CONFIRM}" to overwrite results/.',
            },
        )

    if job.state != "done":
        return {"error": "job not done", "state": job.state.value}

    job_results_dir = API_RUNS_DIR / job_id
    if not job_results_dir.exists():
        return {"error": "job results not found"}

    results_dir = _get_effective_results_dir(request)
    results_dir.mkdir(parents=True, exist_ok=True)

    # Backup current results
    backup_dir = results_dir.parent / f"_backup_{int(time.time())}"
    backup_dir.mkdir(parents=True, exist_ok=True)
    for item in results_dir.iterdir():
        if item.name.startswith("_"):
            continue  # don't backup backups
        dest = backup_dir / item.name
        if item.is_dir():
            shutil.copytree(item, dest, dirs_exist_ok=True)
        else:
            shutil.copy2(item, dest)
    job.log(f"Backed up current results to {backup_dir}")

    # Copy new results in
    for item in job_results_dir.iterdir():
        dest = results_dir / item.name
        if item.is_dir():
            shutil.copytree(item, dest, dirs_exist_ok=True)
        else:
            shutil.copy2(item, dest)
    job.log(f"Promoted job {job_id} results into {results_dir}")
    job.result_link = str(results_dir)

    return {
        "job_id": job_id,
        "promoted": True,
        "backup_dir": str(backup_dir),
        "results_dir": str(results_dir),
    }


@router.get("/jobs")
def list_jobs(request: Request) -> dict[str, Any]:
    """List all jobs."""
    job_manager = _get_job_manager(request)
    jobs = job_manager.list_jobs()
    return {
        "jobs": [
            {
                "id": j.id,
                "type": j.type,
                "state": j.state.value,
                "progress": j.progress,
                "started_at": j.started_at,
                "finished_at": j.finished_at,
                "error_message": j.error_message,
                "result_link": j.result_link,
            }
            for j in jobs
        ]
    }


@router.get("/jobs/{job_id}")
def get_job(request: Request, job_id: str) -> dict[str, Any]:
    """Get a single job: status, progress, log_tail, result_link."""
    job_manager = _get_job_manager(request)
    job = job_manager.get_job(job_id)
    if job is None:
        from api.utils.errors import NotFoundError

        raise NotFoundError("job", job_id)
    return {
        "id": job.id,
        "type": job.type,
        "state": job.state.value,
        "progress": job.progress,
        "started_at": job.started_at,
        "finished_at": job.finished_at,
        "log_tail": job.log_tail,
        "result_link": job.result_link,
        "error_message": job.error_message,
    }


@router.post("/jobs/{job_id}/cancel")
def cancel_job(request: Request, job_id: str) -> dict[str, Any]:
    """Request cancellation of a running job (terminate subprocess tree)."""
    job_manager = _get_job_manager(request)
    ok = job_manager.cancel(job_id)
    if not ok:
        from api.utils.errors import NotFoundError

        job = job_manager.get_job(job_id)
        if job is None:
            raise NotFoundError("job", job_id)
        return {"error": "job cannot be cancelled", "state": job.state.value}
    return {"job_id": job_id, "cancel_requested": True}
