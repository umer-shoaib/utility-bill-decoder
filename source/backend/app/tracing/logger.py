"""Local structured JSONL tracing of every pipeline step and model interaction.

Traces are written to LOG_DIR/trace-YYYYMMDD.jsonl. Secrets are never written; image bytes are
never written (only the image hash). Prompts and model responses are stored verbatim because the
challenge requires the API interaction history; bill images are already redacted by the organisers
and our prompts never ask for personal identifiers.
"""
from __future__ import annotations

import json
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from app.config import get_settings

_lock = threading.Lock()
_SECRET_RE = re.compile(r"(sk-[A-Za-z0-9_\-]{10,}|AQ\.[A-Za-z0-9_\-]{10,}|AIza[A-Za-z0-9_\-]{10,})")


def new_id(prefix: str = "") -> str:
    return f"{prefix}{uuid.uuid4().hex[:12]}"


def _scrub(obj: Any) -> Any:
    if isinstance(obj, str):
        return _SECRET_RE.sub("[REDACTED]", obj)
    if isinstance(obj, dict):
        return {k: _scrub(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_scrub(v) for v in obj]
    return obj


def trace(event: str, **fields: Any) -> None:
    s = get_settings()
    rec = {"ts": datetime.now(timezone.utc).isoformat(), "event": event, **fields}
    line = json.dumps(_scrub(rec), ensure_ascii=False, default=str)
    path = s.log_dir / f"trace-{datetime.now().strftime('%Y%m%d')}.jsonl"
    with _lock:
        with open(path, "a", encoding="utf-8") as f:
            f.write(line + "\n")


class Timer:
    def __enter__(self):
        self.t0 = time.perf_counter()
        return self

    def __exit__(self, *a):
        self.ms = round((time.perf_counter() - self.t0) * 1000)
