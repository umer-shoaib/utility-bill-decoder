"""Batch generation of level1.csv and level2.csv (same service functions as the API/UI)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app.config import get_settings
from app.exports.csv_io import L1_HEADER, L2_HEADER, ExportError, read_template, write_level1, write_level2
from app.extraction.normalizer import to_level1
from app.reasoning.answer import answer_questions
from app.reasoning.facts import build_facts
from app.service import load_result, process_bill
from app.tracing.logger import new_id, trace

IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp")


def find_image(bills_dir: Path, bill_id: str) -> Path | None:
    for ext in IMAGE_EXTS:
        for cand in (bills_dir / f"{bill_id}{ext}", bills_dir / f"{bill_id}{ext.upper()}"):
            if cand.exists():
                return cand
    return None


def level1_line(result: dict) -> str:
    return to_level1(result["canonical"]).to_json_line()


def facts_for(result: dict):
    l1 = __import__("json").loads(level1_line(result))
    return build_facts(result["bill_id"], l1, result["canonical"], result.get("classification", {}))


def answer_bill(result: dict, questions: list[tuple[str, str]], fresh: bool = False) -> dict[str, dict]:
    return answer_questions(facts_for(result), questions, run_id=result["run_id"], fresh=fresh)


def run_batch(bills_dir: Path, l1_template: Path, l2_template: Path, output_dir: Path, fresh: bool = False,
              reuse_results: bool = False, progress=print) -> dict:
    """Process every bill listed in the level1 template, then write both CSVs.
    Raises ExportError (and writes nothing) if any bill failed."""
    s = get_settings()
    batch_id = new_id("batch_")
    l1_rows = read_template(l1_template, L1_HEADER)
    l2_rows = read_template(l2_template, L2_HEADER)
    bill_ids = [r["bill_id"] for r in l1_rows]
    missing = [b for b in bill_ids if find_image(bills_dir, b) is None]
    if missing:
        raise ExportError(f"Images not found in {bills_dir} for: {missing}")
    trace("batch_start", batch_id=batch_id, bills=bill_ids, fresh=fresh)

    def extract(bid: str) -> dict:
        if reuse_results and not fresh:
            prev = load_result(bid)
            if prev and prev.get("status") == "succeeded":
                progress(f"[{bid}] reusing stored extraction {prev['run_id']}")
                return prev
        p = find_image(bills_dir, bid)
        progress(f"[{bid}] extracting {p.name} ...")
        r = process_bill(p.read_bytes(), p.name, bill_id=bid, fresh=fresh)
        progress(f"[{bid}] {r['status']} in {r['duration_ms'] / 1000:.0f}s; uncertain={r.get('unresolved')}")
        return r

    with ThreadPoolExecutor(max(1, s.max_concurrency)) as ex:
        results = dict(zip(bill_ids, ex.map(extract, bill_ids)))
    failed = {b: r.get("errors") for b, r in results.items() if r["status"] != "succeeded"}
    if failed:
        raise ExportError(f"Extraction failed for {list(failed)}: {failed}")

    json_by_bill = {b: level1_line(r) for b, r in results.items()}
    write_level1(l1_template, output_dir / "level1.csv", json_by_bill)
    progress(f"wrote {output_dir / 'level1.csv'}")

    qs_by_bill: dict[str, list[tuple[str, str]]] = {}
    for r in l2_rows:
        qs_by_bill.setdefault(r["bill_id"], []).append((r["question_id"], r["question"]))

    def answer(bid: str):
        progress(f"[{bid}] answering {len(qs_by_bill[bid])} questions ...")
        return bid, answer_bill(results[bid], qs_by_bill[bid], fresh=fresh)

    unknown = [b for b in qs_by_bill if b not in results]
    if unknown:
        raise ExportError(f"level2 template references bills not in level1 template: {unknown}")
    with ThreadPoolExecutor(max(1, s.max_concurrency)) as ex:
        answered = dict(ex.map(answer, list(qs_by_bill)))
    answers = {(b, q): a["answer"] for b, qa in answered.items() for q, a in qa.items()}
    write_level2(l2_template, output_dir / "level2.csv", answers)
    progress(f"wrote {output_dir / 'level2.csv'}")
    methods = {}
    for qa in answered.values():
        for a in qa.values():
            methods[a["method"]] = methods.get(a["method"], 0) + 1
    summary = {"batch_id": batch_id, "bills": len(bill_ids), "level2_rows": len(answers), "answer_methods": methods,
               "uncertain_fields": {b: r.get("unresolved") for b, r in results.items() if r.get("unresolved")},
               "runs": {b: r["run_id"] for b, r in results.items()}}
    trace("batch_end", **summary)
    return {"summary": summary, "results": results, "answers": answered}
