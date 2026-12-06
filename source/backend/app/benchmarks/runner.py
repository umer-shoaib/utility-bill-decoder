"""Benchmark runner on the TRAINING bills only (labels never feed inference).

Experiments (subset of the master plan that is meaningful with our providers):
  E01 secondary (gpt-4.1-mini) only, single full-image call
  E02 primary (OpenAI) only, single full-image call
  E04 primary + secondary consensus (no OCR)
  E05 primary + secondary + OCR evidence consensus
  E09 complete pipeline (E05 + tie-breaker model + targeted crop verification)
Valid cached model outputs are reused (content-addressed cache), so re-running is cheap and reproducible.
"""
from __future__ import annotations

import json
import time
from contextlib import contextmanager
from pathlib import Path

from app.benchmarks.scoring import aggregate, score_bill, score_history
from app.config import get_settings
from app.extraction.parsing import parse_amount

EXPERIMENTS = {
    "E01": {"label": "secondary only", "single": "secondary"},
    "E02": {"label": "primary only", "single": "primary"},
    "E04": {"label": "primary+secondary", "enable_ocr": False, "max_verification_rounds": 0},
    "E05": {"label": "primary+secondary+OCR", "enable_ocr": True, "max_verification_rounds": 0},
    "E09": {"label": "complete pipeline", "enable_ocr": True},
}


@contextmanager
def overrides(**kw):
    s = get_settings()
    old = {k: getattr(s, k) for k in kw}
    for k, v in kw.items():
        setattr(s, k, v)
    try:
        yield
    finally:
        for k, v in old.items():
            setattr(s, k, v)


def _single(role: str, path: Path) -> tuple[dict, dict]:
    from app.extraction.full_image import extract_full_image
    from app.extraction.normalizer import to_level1
    from app.preprocessing.quality import load_image
    from app.workflows.extraction_graph import _png

    s = get_settings()
    li = load_image(path.read_bytes())
    prov, model = (s.primary_provider, s.primary_model) if role == "primary" else (s.secondary_provider, s.secondary_model)
    r = extract_full_image(_png(li.pil, li.sha256, "original"), prov, model)
    return json.loads(to_level1(r.data).to_json_line()), r.data


def run_benchmark(train_dir: Path, experiments: list[str], out_path: Path | None = None) -> dict:
    from app.service import process_bill
    from app.batch import level1_line

    labels = json.loads((train_dir / "labels" / "level1_labels.json").read_text(encoding="utf-8"))
    bills = {p.stem: p for p in (train_dir / "bills").iterdir() if p.stem in labels}
    report = {}
    for ex in experiments:
        cfg = EXPERIMENTS[ex]
        t0 = time.perf_counter()
        results, hist, notes = {}, [], {}
        for bid, path in sorted(bills.items()):
            if "single" in cfg:
                pred, raw = _single(cfg["single"], path)
            else:
                kw = {k: v for k, v in cfg.items() if k != "label"}
                with overrides(**kw):
                    r = process_bill(path.read_bytes(), path.name, bill_id=f"bench_{ex}_{bid}")
                if r["status"] != "succeeded":
                    notes[bid] = r["errors"]
                    continue
                pred, raw = json.loads(level1_line(r)), r["canonical"]
                notes[bid] = {"unresolved": r.get("unresolved"),
                              "failed_rules": [x["rule"] for x in r["rules"] if x["status"] == "fail"]}
            results[bid] = score_bill(pred, labels[bid]["level1"])
            ph = {h.get("month"): parse_amount(h.get("units")) for h in raw.get("usage_history") or [] if h.get("month")}
            hist.append(score_history(ph, labels[bid]["usage_history"]))
        agg = aggregate(results)
        agg["history_correct"] = f"{sum(h['correct'] for h in hist)}/{sum(h['gold'] for h in hist)}"
        agg["wall_seconds"] = round(time.perf_counter() - t0, 1)
        report[ex] = {"config": cfg, "aggregate": agg,
                      "errors": {b: s["wrong"] for b, s in results.items() if s["wrong"]}, "notes": notes}
    if out_path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")
    return report
