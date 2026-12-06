"""
Job manager: single worker thread running subprocess jobs from a bounded queue.

States: queued, running, done, failed, cancelled.
Progress 0-100, log tail ring buffer (last 200 lines), started/finished timestamps, timeout.
"""

from __future__ import annotations

import logging
import os
import signal
import subprocess
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

LOG_TAIL_SIZE = 200
MAX_QUEUE_LENGTH = 100


class JobState(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class Job:
    id: str
    type: str
    command: list[str]
    cwd: str
    env: dict
    timeout_s: float
    state: JobState = JobState.QUEUED
    progress: int = 0
    log_lines: deque = field(default_factory=lambda: deque(maxlen=LOG_TAIL_SIZE))
    started_at: Optional[float] = None
    finished_at: Optional[float] = None
    result_link: Optional[str] = None
    error_message: Optional[str] = None
    cancel_requested: bool = False
    _process: Optional[subprocess.Popen] = None
    _thread: Optional[threading.Thread] = None

    def log(self, line: str) -> None:
        self.log_lines.append(line)
        logger.info("[job %s] %s", self.id, line.rstrip())

    @property
    def log_tail(self) -> list[str]:
        return list(self.log_lines)


class JobManager:
    """Single-worker job queue that runs subprocesses."""

    def __init__(self, max_queue_length: int = MAX_QUEUE_LENGTH):
        self.max_queue_length = max_queue_length
        self.jobs: dict[str, Job] = {}
        self.queue: list[str] = []  # ordered job ids
        self._lock = threading.Lock()
        self._worker_thread: Optional[threading.Thread] = None
        self._stop = False
        self._start_worker()

    # ------------------------------------------------------------------ worker
    def _start_worker(self) -> None:
        self._worker_thread = threading.Thread(target=self._worker_loop, daemon=True)
        self._worker_thread.start()

    def _worker_loop(self) -> None:
        while not self._stop:
            job_id = None
            with self._lock:
                if self.queue:
                    job_id = self.queue.pop(0)
            if job_id is None:
                time.sleep(0.25)
                continue
            self._run_job(job_id)

    def _run_job(self, job_id: str) -> None:
        with self._lock:
            job = self.jobs[job_id]
            job.state = JobState.RUNNING
            job.started_at = time.time()

        try:
            job.log(f"Starting job {job_id} ({job.type})")
            job.log(f"Command: {' '.join(job.command)}")
            job.log(f"Working dir: {job.cwd}")

            proc = subprocess.Popen(
                job.command,
                cwd=job.cwd,
                env=job.env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            with self._lock:
                job._process = proc

            # Stream stdout line by line for progress parsing
            assert proc.stdout is not None
            for line in proc.stdout:
                job.log(line.rstrip("\n"))
                self._update_progress(job, line)
                with self._lock:
                    if job.cancel_requested:
                        job.log("Cancellation requested; terminating process tree")
                        self._terminate_tree(proc)
                        job.state = JobState.CANCELLED
                        job.finished_at = time.time()
                        return

            proc.wait(timeout=job.timeout_s)
            with self._lock:
                job._process = None

            if job.cancel_requested:
                job.state = JobState.CANCELLED
            elif proc.returncode == 0:
                job.state = JobState.DONE
                job.progress = 100
                job.log(f"Job {job_id} completed (exit {proc.returncode})")
            else:
                job.state = JobState.FAILED
                job.error_message = f"subprocess exited with code {proc.returncode}"
                job.log(job.error_message)

        except subprocess.TimeoutExpired:
            with self._lock:
                job._process = None
            job.state = JobState.FAILED
            job.error_message = f"job timed out after {job.timeout_s}s"
            job.log(job.error_message)
            try:
                self._terminate_tree(None)
            except Exception:
                pass
        except Exception as exc:  # noqa: BLE001
            job.state = JobState.FAILED
            job.error_message = str(exc)
            job.log(f"Job {job_id} failed: {exc}")
        finally:
            job.finished_at = time.time()

    # ------------------------------------------------------------------ public
    def enqueue(self, job: Job) -> str:
        """Add a job to the queue. Returns job id."""
        with self._lock:
            if len(self.queue) >= self.max_queue_length:
                raise ValueError("job queue is full")
            self.jobs[job.id] = job
            self.queue.append(job.id)
        return job.id

    def get_job(self, job_id: str) -> Optional[Job]:
        with self._lock:
            return self.jobs.get(job_id)

    def list_jobs(self) -> list[Job]:
        with self._lock:
            queued = [self.jobs[jid] for jid in self.queue if jid in self.jobs]
            running_done = [
                j for j in self.jobs.values() if j.state != JobState.QUEUED
            ]
            return queued + sorted(running_done, key=lambda j: j.id)

    def cancel(self, job_id: str) -> bool:
        """Request cancellation of a running job."""
        with self._lock:
            job = self.jobs.get(job_id)
            if job is None:
                return False
            if job.state in (JobState.DONE, JobState.FAILED, JobState.CANCELLED):
                return False
            job.cancel_requested = True
            if job.state == JobState.QUEUED:
                job.state = JobState.CANCELLED
                job.finished_at = time.time()
            return True

    def _update_progress(self, job: Job, line: str) -> None:
        """Parse coarse progress from stdout where possible."""
        text = line.lower()
        if "starting eval" in text or "eval" in text and "start" in text:
            job.progress = max(job.progress, 5)
        elif "simulating" in text or "generate" in text:
            job.progress = max(job.progress, 20)
        elif "train" in text:
            job.progress = max(job.progress, 40)
        elif "benchmark" in text or "reconstruction" in text:
            job.progress = max(job.progress, 70)
        elif "complete" in text or "finished" in text or "done" in text:
            job.progress = max(job.progress, 95)

    @staticmethod
    def _terminate_tree(proc: Optional[subprocess.Popen]) -> None:
        """Terminate the subprocess and its children (best effort)."""
        if proc is None:
            return
        try:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
        except Exception:  # noqa: BLE001
            pass

    def mark_stale_running_failed(self) -> int:
        """On startup, mark any job left running as failed('server restarted')."""
        count = 0
        with self._lock:
            for job in self.jobs.values():
                if job.state == JobState.RUNNING:
                    job.state = JobState.FAILED
                    job.error_message = "server restarted while job was running"
                    job.finished_at = time.time()
                    count += 1
        return count

    def shutdown(self) -> None:
        self._stop = True
        if self._worker_thread is not None:
            self._worker_thread.join(timeout=5)
