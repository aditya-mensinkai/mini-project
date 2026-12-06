"""
Benchmark results reader (Phase 3).
"""

import logging
from pathlib import Path
from typing import Any
import hashlib
import subprocess

import pandas as pd
from fastapi import APIRouter, Request

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/benchmark")
async def benchmark(request: Request) -> dict[str, Any]:
    """
    Read existing benchmark results from results/*.csv files.

    Returns raw CSV data, computed summaries, file metadata, git commit,
    and possibly_stale warnings if result files are older than config/models.
    """
    pipeline = request.app.state.pipeline_service
    results_dir = Path(pipeline.config["paths"]["results_dir"])

    result = {
        "files": [],
        "summaries": {},
        "missing_files": [],
        "git_commit": None,
        "possibly_stale": [],
    }

    # Expected CSV files
    expected_files = [
        "benchmark_reconstruction.csv",
        "benchmark_noise.csv",
        "benchmark_dropout.csv",
        "benchmark_svd_vs_mmse.csv",
        "benchmark_controllers.csv",
        "timing_latency.csv",
    ]

    # Read each file
    for filename in expected_files:
        file_path = results_dir / filename
        if file_path.exists():
            # File metadata
            stat = file_path.stat()
            with open(file_path, "rb") as f:
                file_hash = hashlib.sha256(f.read()).hexdigest()[:16]

            result["files"].append({
                "name": filename,
                "mtime_iso": stat.st_mtime,
                "size": stat.st_size,
                "sha256_prefix": file_hash,
            })

            # Read CSV
            df = pd.read_csv(file_path)
            result["summaries"][filename.replace(".csv", "")] = {
                "rows": len(df),
                "columns": df.columns.tolist(),
                "data": df.to_dict(orient="records"),
            }

            # Check staleness
            config_mtime = Path("config.yaml").stat().st_mtime if Path("config.yaml").exists() else 0
            models_dir = Path(pipeline.config["paths"]["models_dir"])
            model_files = list(models_dir.glob("*.pt"))
            newest_model_mtime = max([f.stat().st_mtime for f in model_files], default=0)

            if stat.st_mtime < config_mtime:
                result["possibly_stale"].append({
                    "file": filename,
                    "reason": f"older than config.yaml"
                })
            if stat.st_mtime < newest_model_mtime:
                result["possibly_stale"].append({
                    "file": filename,
                    "reason": f"older than model checkpoints"
                })
        else:
            result["missing_files"].append(filename)

    # Git commit
    try:
        git_commit = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=1
        )
        if git_commit.returncode == 0:
            result["git_commit"] = git_commit.stdout.strip()
    except Exception:
        pass

    return result
