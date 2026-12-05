"""Export a sanitised copy of the real model-call history (prompts + responses) from logs/trace-*.jsonl.

Usage (from source/backend):  python -m app.tracing.export ../ai_usage/api_interactions_sample.jsonl
Keeps only actual (cache-miss or error) model calls; secrets are already scrubbed at write time and
are scrubbed again here; long digit runs (possible identifiers) are masked.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from app.config import get_settings
from app.tracing.logger import _scrub

_IDENT = re.compile(r"\b\d{10,}\b|\b\d{5}-\d{7}-\d\b")


def export(out: Path, max_response_chars: int = 20000) -> int:
    n = 0
    with open(out, "w", encoding="utf-8") as f:
        for p in sorted(get_settings().log_dir.glob("trace-*.jsonl")):
            for line in p.read_text(encoding="utf-8").splitlines():
                try:
                    d = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if d.get("event") != "llm_call" or d.get("cache") == "hit":
                    continue
                rec = {k: d.get(k) for k in ("ts", "run_id", "purpose", "provider", "model", "attempt", "status",
                                             "duration_ms", "usage", "images", "system", "prompt", "response", "error")
                       if d.get(k) is not None}
                if isinstance(rec.get("response"), str):
                    rec["response"] = rec["response"][:max_response_chars]
                s = json.dumps(_scrub(rec), ensure_ascii=False)
                f.write(_IDENT.sub("[ID]", s) + "\n")
                n += 1
    return n


if __name__ == "__main__":
    print(export(Path(sys.argv[1])), "interactions exported")
