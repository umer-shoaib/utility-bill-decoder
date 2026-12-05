"""Bounded in-process job manager (no Redis/Celery): queued -> running -> succeeded/failed with stage progress."""
from __future__ import annotations

import threading
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Callable

from app.tracing.logger import trace

_MAX_JOBS_KEPT = 200


class JobManager:
    def __init__(self, workers: int = 2):
        self._ex = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="job")
        self._jobs: dict[str, dict] = {}
        self._lock = threading.Lock()

    def submit(self, kind: str, fn: Callable[[Callable[[str], None]], Any], **meta) -> dict:
        jid = uuid.uuid4().hex[:12]
        job = {"id": jid, "kind": kind, "status": "queued", "stage": "queued", "log": [], "result": None,
               "error": None, "created_at": datetime.now(timezone.utc).isoformat(), **meta}
        with self._lock:
            self._jobs[jid] = job
            if len(self._jobs) > _MAX_JOBS_KEPT:
                for k in list(self._jobs)[: len(self._jobs) - _MAX_JOBS_KEPT]:
                    if self._jobs[k]["status"] in ("succeeded", "failed"):
                        self._jobs.pop(k, None)

        def progress(stage: str):
            with self._lock:
                job["stage"] = stage
                job["log"].append(stage)
                job["log"] = job["log"][-200:]

        def run():
            job["status"] = "running"
            try:
                job["result"] = fn(progress)
                job["status"] = "succeeded"
                job["stage"] = "done"
            except Exception as e:  # noqa: BLE001
                job["status"] = "failed"
                job["error"] = str(e)[:1000]
                trace("job_failed", job_id=jid, kind=kind, error=str(e), tb=traceback.format_exc()[-2000:])
            job["finished_at"] = datetime.now(timezone.utc).isoformat()

        self._ex.submit(run)
        return job

    def get(self, jid: str) -> dict | None:
        with self._lock:
            j = self._jobs.get(jid)
            return dict(j) if j else None

    def active_for(self, key: str, value: str) -> dict | None:
        with self._lock:
            for j in self._jobs.values():
                if j.get(key) == value and j["status"] in ("queued", "running"):
                    return dict(j)
        return None


jobs = JobManager()
