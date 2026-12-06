"""Config loading + a small deep-merge used to apply per-request overrides."""

from __future__ import annotations

import copy
import os
from functools import lru_cache
from pathlib import Path

import yaml

# Repo root = parent of this package's directory.
ROOT = Path(__file__).resolve().parent.parent


def _config_path() -> Path:
    return Path(os.environ.get("AO_CONFIG", ROOT / "config.yaml"))


@lru_cache(maxsize=1)
def base_config() -> dict:
    with open(_config_path(), "r") as f:
        return yaml.safe_load(f)


def merged_config(overrides: dict | None) -> dict:
    """Deep-merge request overrides onto the base config (never mutates base)."""
    cfg = copy.deepcopy(base_config())
    if overrides:
        _deep_update(cfg, overrides)
    return cfg


def _deep_update(dst: dict, src: dict) -> None:
    for k, v in src.items():
        if isinstance(v, dict) and isinstance(dst.get(k), dict):
            _deep_update(dst[k], v)
        elif v is not None:
            dst[k] = v


def results_dir() -> Path:
    return ROOT / base_config()["paths"]["results_dir"]


def dataset_path() -> Path:
    return ROOT / base_config()["paths"]["data_dir"] / "dataset.h5"


def models_dir() -> Path:
    return ROOT / base_config()["paths"]["models_dir"]
