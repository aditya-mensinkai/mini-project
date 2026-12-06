"""
Run store: SQLite-backed record of every compute run.

Single connection manager, WAL mode, schema_version table for migrations.
Records params + SUMMARY only. Arrays live in results/api_cache NPZ files
referenced by artifact_path.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 1


class RunStore:
    """Thread-safe SQLite store for run records."""

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self._lock = threading.Lock()
        self._init_db()

    def _get_conn(self) -> sqlite3.Connection:
        """Get a thread-local SQLite connection in WAL mode."""
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(str(self.db_path), timeout=30, isolation_level=None)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            self._local.conn = conn
        return conn

    def _init_db(self) -> None:
        """Create tables and record schema version."""
        with self._lock:
            conn = self._get_conn()
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_version (
                    version INTEGER PRIMARY KEY
                )
                """
            )
            row = conn.execute("SELECT version FROM schema_version").fetchone()
            if row is None:
                conn.execute("INSERT INTO schema_version (version) VALUES (?)", (SCHEMA_VERSION,))
            elif row["version"] != SCHEMA_VERSION:
                logger.warning(
                    "Schema version mismatch: stored=%d expected=%d",
                    row["version"],
                    SCHEMA_VERSION,
                )

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS runs (
                    id TEXT PRIMARY KEY,
                    type TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'queued',
                    params_json TEXT,
                    summary_json TEXT,
                    source_id TEXT,
                    data_source TEXT,
                    config_hash TEXT,
                    git_commit TEXT,
                    checkpoint_shas_json TEXT,
                    created_at TEXT NOT NULL,
                    duration_ms REAL,
                    artifact_path TEXT,
                    artifact_missing INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_runs_type ON runs(type)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_runs_created_at ON runs(created_at)"
            )

    def _now_iso(self) -> str:
        return datetime.now(timezone.utc).isoformat()

    def _resolve_path_safe(self, artifact_path: Optional[str]) -> Optional[Path]:
        """Resolve artifact path; return None if not under results/api_cache."""
        if not artifact_path:
            return None
        p = Path(artifact_path)
        # Resolve to absolute, then check it's under the api_cache dir.
        cache_root = Path("results/api_cache").resolve()
        try:
            resolved = p.resolve()
        except Exception:
            return None
        if cache_root not in resolved.parents and resolved != cache_root:
            return None
        return resolved

    def create_run(
        self,
        run_type: str,
        params: dict,
        summary: dict,
        source_id: Optional[str] = None,
        data_source: Optional[str] = None,
        config_hash: Optional[str] = None,
        git_commit: Optional[str] = None,
        checkpoint_shas: Optional[dict] = None,
        artifact_path: Optional[str] = None,
        duration_ms: Optional[float] = None,
    ) -> str:
        """Insert a completed run record and return its id."""
        run_id = str(uuid.uuid4())
        now = self._now_iso()
        artifact_missing = 0
        safe_path = self._resolve_path_safe(artifact_path)
        if artifact_path and safe_path is None:
            artifact_missing = 1  # path outside allowed cache dir -> not stored safely

        with self._lock:
            conn = self._get_conn()
            conn.execute(
                """
                INSERT INTO runs
                (id, type, status, params_json, summary_json, source_id, data_source,
                 config_hash, git_commit, checkpoint_shas_json, created_at, duration_ms,
                 artifact_path, artifact_missing)
                VALUES (?, ?, 'done', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    run_type,
                    json.dumps(params, default=str),
                    json.dumps(summary, default=str),
                    source_id,
                    data_source,
                    config_hash,
                    git_commit,
                    json.dumps(checkpoint_shas or {}, default=str),
                    now,
                    duration_ms,
                    str(safe_path) if safe_path else artifact_path,
                    artifact_missing,
                ),
            )
        return run_id

    def get_run(self, run_id: str) -> Optional[dict]:
        """Fetch a single run record by id."""
        with self._lock:
            conn = self._get_conn()
            row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        if row is None:
            return None
        return dict(row)

    def list_runs(
        self,
        limit: int = 50,
        offset: int = 0,
        run_type: Optional[str] = None,
    ) -> list[dict]:
        """List runs ordered newest first, with optional type filter."""
        with self._lock:
            conn = self._get_conn()
            if run_type:
                rows = conn.execute(
                    """
                    SELECT * FROM runs WHERE type = ?
                    ORDER BY created_at DESC
                    LIMIT ? OFFSET ?
                    """,
                    (run_type, limit, offset),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM runs
                    ORDER BY created_at DESC
                    LIMIT ? OFFSET ?
                    """,
                    (limit, offset),
                ).fetchall()
        return [dict(r) for r in rows]

    def delete_run(self, run_id: str) -> bool:
        """
        Delete a run record. Delete the artifact file only if its resolved
        path is inside results/api_cache. Never delete presets, benchmark files,
        or uploads still referenced by other runs.
        Returns True if a row was deleted.
        """
        with self._lock:
            conn = self._get_conn()
            row = conn.execute("SELECT artifact_path FROM runs WHERE id = ?", (run_id,)).fetchone()
            if row is None:
                return False
            artifact_path = row["artifact_path"]
            safe_path = self._resolve_path_safe(artifact_path)
            if safe_path is not None and safe_path.exists():
                try:
                    safe_path.unlink()
                except OSError as e:
                    logger.warning("Failed to delete artifact %s: %s", safe_path, e)
            conn.execute("DELETE FROM runs WHERE id = ?", (run_id,))
        return True

    def reconcile_missing_artifacts(self) -> int:
        """Mark runs whose artifact file is missing as artifact_missing=1. Returns count marked."""
        with self._lock:
            conn = self._get_conn()
            rows = conn.execute("SELECT id, artifact_path FROM runs").fetchall()
            count = 0
            for row in rows:
                safe_path = self._resolve_path_safe(row["artifact_path"])
                missing = 1 if (safe_path is None or not safe_path.exists()) else 0
                if missing:
                    conn.execute(
                        "UPDATE runs SET artifact_missing = 1 WHERE id = ?", (row["id"],)
                    )
                    count += 1
        return count

    def enforce_retention(self, max_runs: int, max_cache_mb: float) -> list[str]:
        """
        Evict oldest runs/artifacts first until under max_runs and max_cache_mb.
        Returns list of evicted run ids.
        """
        with self._lock:
            conn = self._get_conn()
            evicted: list[str] = []

            # Evict by count first (oldest first)
            rows = conn.execute(
                "SELECT id FROM runs ORDER BY created_at ASC LIMIT ?",
                (max(0, conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0] - max_runs),),
            ).fetchall()
            for row in rows:
                self._delete_record_only(conn, row["id"])
                evicted.append(row["id"])

            # Evict by cache size
            total_bytes = 0
            cache_dir = Path("results/api_cache")
            if cache_dir.exists():
                total_bytes = sum(f.stat().st_size for f in cache_dir.rglob("*") if f.is_file())
            max_bytes = int(max_cache_mb * 1024 * 1024)

            while total_bytes > max_bytes:
                row = conn.execute(
                    "SELECT id, artifact_path FROM runs ORDER BY created_at ASC LIMIT 1"
                ).fetchone()
                if row is None:
                    break
                safe_path = self._resolve_path_safe(row["artifact_path"])
                freed = 0
                if safe_path is not None and safe_path.exists():
                    freed = safe_path.stat().st_size
                    safe_path.unlink()
                self._delete_record_only(conn, row["id"])
                evicted.append(row["id"])
                total_bytes -= freed

        return evicted

    def _delete_record_only(self, conn: sqlite3.Connection, run_id: str) -> None:
        conn.execute("DELETE FROM runs WHERE id = ?", (run_id,))

    def close(self) -> None:
        conn = getattr(self._local, "conn", None)
        if conn is not None:
            conn.close()
            self._local.conn = None
