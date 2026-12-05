"""Repository functions over the SQLite store (thread-safe via per-call sessions)."""
from __future__ import annotations

import threading

from sqlalchemy import select

from app.database.models import (Bill, CanonicalBill, ExtractionResult, FieldEvidence, ProcessingRun,
                                  ReasoningResult, ValidationIssue, get_sessionmaker)

_wlock = threading.Lock()  # SQLite: serialise writes


def upsert_bill(bill_id: str, sha: str, filename: str, path: str, mime: str) -> None:
    with _wlock, get_sessionmaker()() as s:
        b = s.get(Bill, bill_id)
        if b is None:
            s.add(Bill(id=bill_id, image_sha256=sha, filename=filename, image_path=path, mime=mime))
        else:
            b.image_sha256, b.filename, b.image_path, b.mime = sha, filename, path, mime
        s.commit()


def get_bill(bill_id: str) -> Bill | None:
    with get_sessionmaker()() as s:
        return s.get(Bill, bill_id)


def save_run(result: dict) -> None:
    with _wlock, get_sessionmaker()() as s:
        run_id = result["run_id"]
        s.add(ProcessingRun(id=run_id, bill_id=result["bill_id"], status=result["status"], config=result["config"],
                            stages=result.get("stages", []), errors=result.get("errors", []),
                            duration_ms=result.get("duration_ms", 0)))
        for c in result.get("candidates", []):
            s.add(ExtractionResult(run_id=run_id, source=c["source"], role=c["role"], raw=c["raw"]))
        if result["status"] == "succeeded":
            s.add(CanonicalBill(run_id=run_id, bill_id=result["bill_id"], canonical=result["canonical"],
                                level1=result["level1"], classification=result["classification"]))
            for d in result.get("decisions", []):
                s.add(FieldEvidence(run_id=run_id, field=d["field"], status=d["status"], detail=d))
            for r in result.get("rules", []):
                s.add(ValidationIssue(run_id=run_id, rule=r["rule"], status=r["status"], detail=r["detail"]))
        s.commit()


def latest_canonical(bill_id: str) -> CanonicalBill | None:
    with get_sessionmaker()() as s:
        q = (select(CanonicalBill).join(ProcessingRun, ProcessingRun.id == CanonicalBill.run_id)
             .where(CanonicalBill.bill_id == bill_id).order_by(ProcessingRun.started_at.desc()).limit(1))
        return s.execute(q).scalars().first()


def latest_run(bill_id: str) -> ProcessingRun | None:
    with get_sessionmaker()() as s:
        q = (select(ProcessingRun).where(ProcessingRun.bill_id == bill_id)
             .order_by(ProcessingRun.started_at.desc()).limit(1))
        return s.execute(q).scalars().first()


def evidence_for(run_id: str) -> tuple[list[dict], list[dict]]:
    with get_sessionmaker()() as s:
        ev = [e.detail for e in s.execute(select(FieldEvidence).where(FieldEvidence.run_id == run_id)).scalars()]
        vi = [{"rule": v.rule, "status": v.status, "detail": v.detail}
              for v in s.execute(select(ValidationIssue).where(ValidationIssue.run_id == run_id)).scalars()]
        return ev, vi


def save_answer(bill_id: str, run_id: str, qid: str, question: str, answer: str, facts: dict, method: str):
    with _wlock, get_sessionmaker()() as s:
        s.add(ReasoningResult(bill_id=bill_id, run_id=run_id, question_id=qid, question=question, answer=answer,
                              facts=facts, method=method))
        s.commit()
