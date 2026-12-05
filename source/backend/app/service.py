"""Shared service layer: the CLI, batch export and FastAPI all call these functions."""
from __future__ import annotations

import json
import re
import shutil
import time
from pathlib import Path

from app.config import get_settings
from app.database import repository as repo
from app.preprocessing.quality import load_image
from app.tracing.logger import new_id, trace
from app.workflows.extraction_graph import PROMPT_VERSION, get_graph

PIPELINE_VERSION = "pipeline-v1"
_SAFE = re.compile(r"[^A-Za-z0-9_.-]")


def safe_bill_id(name: str) -> str:
    stem = Path(name).stem
    return _SAFE.sub("_", stem)[:64] or "bill"


def config_snapshot() -> dict:
    s = get_settings()
    return {"pipeline": PIPELINE_VERSION, "prompt": PROMPT_VERSION,
            "primary": f"{s.primary_provider}:{s.primary_model}", "primary_fallback": s.primary_fallback or None,
            "secondary": f"{s.secondary_provider}:{s.secondary_model}" if s.enable_secondary else None,
            "secondary_fallback": s.secondary_fallback or None,
            "tiebreak": f"{s.tiebreak_provider}:{s.tiebreak_model}", "tiebreak_fallback": s.tiebreak_fallback or None,
            "verifier": f"{s.verifier_provider}:{s.verifier_model}", "ocr": s.enable_ocr,
            "max_rounds": s.max_verification_rounds}


def store_original(bill_id: str, data: bytes, ext: str) -> Path:
    d = get_settings().cache_dir / "originals"
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{bill_id}{ext}"
    if not p.exists() or p.read_bytes() != data:
        p.write_bytes(data)
    return p


def process_bill(data: bytes, filename: str, bill_id: str | None = None, fresh: bool = False,
                 progress=None) -> dict:
    """Run the full extraction graph on one image. Never raises for model errors: returns status=failed."""
    s = get_settings()
    bill_id = bill_id or safe_bill_id(filename)
    run_id = new_id("run_")
    t0 = time.perf_counter()
    li = load_image(data, s.max_upload_bytes)  # raises ImageValidationError for bad input
    ext = ".jpg" if li.fmt == "JPEG" else f".{li.fmt.lower()}"
    path = store_original(bill_id, data, ext)
    repo.upsert_bill(bill_id, li.sha256, Path(filename).name, str(path), li.mime)
    trace("run_start", run_id=run_id, bill_id=bill_id, image_sha256=li.sha256, config=config_snapshot(), fresh=fresh)
    result: dict = {"bill_id": bill_id, "run_id": run_id, "image_sha256": li.sha256, "config": config_snapshot(),
                    "image": {"width": li.width, "height": li.height, "format": li.fmt, "metrics": li.metrics}}
    state = {"run_id": run_id, "fresh": fresh, "image": li, "candidates": [], "errors": [], "stages": []}
    try:
        final = None
        for update in get_graph().stream(state, stream_mode="values"):
            final = update
            if progress and update.get("stages"):
                progress(update["stages"][-1]["stage"])
        assert final is not None
        result.update({
            "status": "succeeded", "level1": final["level1"], "rules": final.get("rules", []),
            "decisions": final.get("decisions", []), "unresolved": final.get("unresolved", []),
            "classification": final.get("classification", {}), "stages": final.get("stages", []),
            "errors": final.get("errors", []),
            "candidates": [{k: c[k] for k in ("source", "role", "variant", "raw")} for c in final.get("candidates", [])],
            "canonical": _public_canonical(final["resolved_raw"]),
        })
    except Exception as e:  # noqa: BLE001 - surfaced to caller as a failed run
        result.update({"status": "failed", "errors": state.get("errors", []) + [{"stage": "pipeline", "error": str(e)}],
                       "stages": [], "candidates": []})
        trace("run_failed", run_id=run_id, bill_id=bill_id, error=str(e))
    result["duration_ms"] = round((time.perf_counter() - t0) * 1000)
    repo.save_run(result)
    _write_result_json(result)
    trace("run_end", run_id=run_id, bill_id=bill_id, status=result["status"], ms=result["duration_ms"])
    return result


def _public_canonical(raw: dict) -> dict:
    """Canonical bill without internal bookkeeping keys."""
    return {k: v for k, v in raw.items() if not k.startswith("_")}


def _write_result_json(result: dict) -> None:
    d = get_settings().cache_dir / "results"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{result['bill_id']}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1, default=str),
                                                  encoding="utf-8")


def load_result(bill_id: str) -> dict | None:
    p = get_settings().cache_dir / "results" / f"{safe_bill_id(bill_id)}.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def copy_into_dataset(src: Path, dest_dir: Path) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    out = dest_dir / src.name
    shutil.copy2(src, out)
    return out
