"""REST API. The frontend never talks to model providers directly; everything goes through here."""
from __future__ import annotations

import json
import re
from decimal import Decimal
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.api.jobs import jobs
from app.config import get_settings
from app.database import repository as repo
from app.exports.csv_io import validate_outputs
from app.llm.client import LLMError
from app.preprocessing.quality import ImageValidationError, load_image
from app.service import load_result, process_bill, safe_bill_id, store_original

router = APIRouter(prefix="/api")
_ID = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
DATASETS = ("test", "train")


# ---------------------------------------------------------------- models
class UploadResponse(BaseModel):
    bill_id: str
    filename: str
    width: int
    height: int
    quality: dict
    image_url: str


class JobResponse(BaseModel):
    id: str
    kind: str
    status: str
    stage: str
    log: list[str] = []
    error: str | None = None
    result: dict | None = None
    bill_id: str | None = None


class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)


class BatchRequest(BaseModel):
    dataset: str = Field(default="test", description="'test' or 'train' — configured local dataset only")
    fresh: bool = False


def _check_id(bill_id: str) -> str:
    if not _ID.match(bill_id):
        raise HTTPException(400, "Invalid bill id.")
    return bill_id


def _result_or_404(bill_id: str) -> dict:
    r = load_result(_check_id(bill_id))
    if not r:
        raise HTTPException(404, "This bill has not been processed yet.")
    if r.get("status") != "succeeded":
        raise HTTPException(422, "Processing failed for this bill: " + "; ".join(
            e.get("error", "") for e in r.get("errors", []))[:500])
    return r


def _job_out(j: dict) -> dict:
    return {k: j.get(k) for k in ("id", "kind", "status", "stage", "log", "error", "result", "bill_id")}


# ---------------------------------------------------------------- health
@router.get("/health")
def health():
    s = get_settings()
    ocr_ok = True
    try:
        import paddleocr  # noqa: F401
    except Exception:  # noqa: BLE001
        ocr_ok = False
    return {"status": "ok",
            "keys": {"openai": bool(s.openai_api_key)},
            "models": {"primary": s.primary_model,
                       "secondary": s.secondary_model if s.enable_secondary else None,
                       "tiebreak": s.tiebreak_model,
                       "verifier": s.verifier_model,
                       "reasoning": s.reasoning_model},
            "roles": [
                {"name": "Bill reader", "model": s.primary_model,
                 "purpose": "Reads the whole bill image and transcribes every printed value."},
                {"name": "Second reader", "model": s.secondary_model if s.enable_secondary else "off",
                 "purpose": "Reads the bill again independently so each value can be cross-checked."},
                {"name": "Tie-breaker", "model": s.tiebreak_model,
                 "purpose": "Only when the readers disagree: re-reads an enhanced copy of the image."},
                {"name": "Zoom check", "model": s.verifier_model,
                 "purpose": "Re-reads a zoomed crop of any field that is still disputed."},
                {"name": "Answers & chat", "model": s.reasoning_model,
                 "purpose": "Words the answers; all numbers are computed by code and verified."},
                {"name": "Local OCR", "model": "PaddleOCR (on this PC)",
                 "purpose": "Independently confirms that extracted numbers are printed on the bill."},
            ],
            "ocr_available": ocr_ok and s.enable_ocr,
            "warnings": ([] if s.key_for(s.primary_provider) else [f"Missing API key for {s.primary_provider}"])
            + ([] if not s.enable_secondary or s.key_for(s.secondary_provider) else [f"Missing API key for {s.secondary_provider}"]),
            "privacy_notice": "Bill images are sent to the OpenAI API for reading. "
                              "OCR runs locally."}


# ---------------------------------------------------------------- bills
@router.post("/bills/upload", response_model=UploadResponse)
async def upload(file: UploadFile = File(...)):
    s = get_settings()
    data = await file.read(s.max_upload_bytes + 1)
    try:
        li = load_image(data, s.max_upload_bytes)
    except ImageValidationError as e:
        raise HTTPException(400, str(e))
    bill_id = f"{safe_bill_id(file.filename or 'upload')}-{li.sha256[:6]}"
    ext = ".jpg" if li.fmt == "JPEG" else f".{li.fmt.lower()}"
    path = store_original(bill_id, data, ext)
    repo.upsert_bill(bill_id, li.sha256, Path(file.filename or "upload").name, str(path), li.mime)
    return UploadResponse(bill_id=bill_id, filename=Path(file.filename or "upload").name, width=li.width,
                          height=li.height, quality=li.metrics, image_url=f"/api/bills/{bill_id}/image")


@router.get("/samples")
def samples():
    """Bills available in the configured local dataset folders (to 'select' instead of upload)."""
    s = get_settings()
    out = []
    for ds in DATASETS:
        d = s.data_dir / ds / "bills"
        if d.exists():
            for p in sorted(d.iterdir()):
                if p.suffix.lower() in (".png", ".jpg", ".jpeg"):
                    out.append({"dataset": ds, "bill_id": p.stem, "filename": p.name,
                                "processed": bool((s.cache_dir / "results" / f"{p.stem}.json").exists())})
    return out


@router.post("/samples/{dataset}/{bill_id}", response_model=UploadResponse)
def load_sample(dataset: str, bill_id: str):
    if dataset not in DATASETS:
        raise HTTPException(400, "Unknown dataset.")
    _check_id(bill_id)
    from app.batch import find_image
    p = find_image(get_settings().data_dir / dataset / "bills", bill_id)
    if p is None:
        raise HTTPException(404, "Sample bill not found.")
    data = p.read_bytes()
    li = load_image(data)
    path = store_original(bill_id, data, p.suffix.lower())
    repo.upsert_bill(bill_id, li.sha256, p.name, str(path), li.mime)
    return UploadResponse(bill_id=bill_id, filename=p.name, width=li.width, height=li.height, quality=li.metrics,
                          image_url=f"/api/bills/{bill_id}/image")


@router.get("/bills/{bill_id}/image")
def bill_image(bill_id: str):
    b = repo.get_bill(_check_id(bill_id))
    if not b:
        raise HTTPException(404, "Unknown bill.")
    p = Path(b.image_path).resolve()
    root = (get_settings().cache_dir / "originals").resolve()
    if root not in p.parents or not p.exists():
        raise HTTPException(404, "Image not available.")
    return FileResponse(p, media_type=b.mime)


@router.post("/bills/{bill_id}/process", response_model=JobResponse)
def process(bill_id: str, fresh: bool = False):
    b = repo.get_bill(_check_id(bill_id))
    if not b:
        raise HTTPException(404, "Unknown bill. Upload it first.")
    running = jobs.active_for("bill_id", bill_id)
    if running:
        return _job_out(running)
    data = Path(b.image_path).read_bytes()

    def work(progress):
        r = process_bill(data, b.filename, bill_id=bill_id, fresh=fresh, progress=progress)
        if r["status"] != "succeeded":
            raise RuntimeError(_friendly(r.get("errors", [])))
        return {"bill_id": bill_id, "run_id": r["run_id"], "unresolved": r.get("unresolved", [])}

    return _job_out(jobs.submit("process", work, bill_id=bill_id))


def _friendly(errors: list[dict]) -> str:
    msgs = [e.get("error", "") for e in errors]
    joined = " | ".join(msgs)
    if "Missing API key" in joined:
        return "Missing API key: set OPENAI_API_KEY in source/.env and restart the backend."
    if "authentication" in joined.lower():
        return "The AI provider rejected the API key. Check the key in source/.env."
    if "quota" in joined.lower() or "429" in joined:
        return "The AI provider's rate limit or quota was hit. Wait a minute and retry."
    return "Processing failed: " + joined[:400]


@router.get("/bills/{bill_id}")
def get_bill(bill_id: str):
    r = load_result(_check_id(bill_id))
    b = repo.get_bill(bill_id)
    if not r and not b:
        raise HTTPException(404, "Unknown bill.")
    if not r:
        return {"bill_id": bill_id, "status": "uploaded", "image_url": f"/api/bills/{bill_id}/image"}
    out = {"bill_id": bill_id, "status": r["status"], "run_id": r["run_id"], "image_url": f"/api/bills/{bill_id}/image",
           "image": r.get("image"), "config": r.get("config"), "errors": r.get("errors", [])}
    if r["status"] == "succeeded":
        from app.batch import facts_for, level1_line
        f = facts_for(r)
        c = r["canonical"]
        out.update({
            "level1": json.loads(level1_line(r)), "classification": r.get("classification"),
            "unresolved": r.get("unresolved", []),
            "details": {
                "tariff_category": c.get("tariff_category"), "customer_type": c.get("customer_type"),
                "connected_load": c.get("connected_load"), "net_charges": c.get("net_charges"),
                "meter_registers": c.get("meter_registers"), "late_payment": c.get("late_payment"), "fpa": c.get("fpa"),
                "charge_lines": [{"label": x["label"], "type": x["type"], "amount": float(x["amount"])} for x in f.charges],
                "tax_lines": [{"label": x["label"], "type": x["type"], "amount": float(x["amount"])} for x in f.taxes],
                "other_facts": c.get("other_facts"),
            },
            "duration_ms": r.get("duration_ms"),
        })
    return out


@router.get("/bills/{bill_id}/evidence")
def evidence(bill_id: str):
    r = _result_or_404(bill_id)
    from app.verification.consensus import level1_view
    cands = []
    for c in r.get("candidates", []):
        v = level1_view(c["raw"])
        v.pop("line_items", None)
        cands.append({"source": c["source"], "role": c["role"], "variant": c.get("variant"),
                      "level1": json.loads(json.dumps(v, default=str))})
    return {"decisions": r.get("decisions", []), "rules": r.get("rules", []), "candidates": cands,
            "unresolved": r.get("unresolved", []), "stages": r.get("stages", []), "errors": r.get("errors", []),
            "uncertain_fields_reported": sorted({u for c in r.get("candidates", []) for u in c["raw"].get("uncertain_fields") or []})}


@router.post("/bills/{bill_id}/ask")
def ask(bill_id: str, req: AskRequest):
    r = _result_or_404(bill_id)
    from app.batch import facts_for
    from app.reasoning.router import ask as ask_fn
    try:
        res = ask_fn(facts_for(r), req.question, run_id=r["run_id"])
    except LLMError as e:
        raise HTTPException(503, f"AI model error: {e}")
    repo.save_answer(bill_id, r["run_id"], res.get("intent", ""), req.question, res["answer"],
                     json.loads(json.dumps(res.get("facts", {}), default=str)), res.get("method", ""))
    return json.loads(json.dumps(res, default=str))


@router.get("/bills/{bill_id}/analytics")
def analytics(bill_id: str):
    r = _result_or_404(bill_id)
    from app.batch import facts_for
    from app.reasoning.tools import QUESTION_TOOLS
    f = facts_for(r)
    hist = [{"month": h.month, "units": float(h.units) if h.units is not None else None,
             "current": h.month == f.bill_month} for h in f.series_with_current()]
    pays = [{"month": p.month, "billed": float(p.billed) if p.billed is not None else None,
             "payment": float(p.payment) if p.payment is not None else None, "pay_date": p.pay_date} for p in f.payments]
    insights = {}
    for q in ("Q2", "Q6", "Q9"):
        try:
            insights[q] = QUESTION_TOOLS[q](f)["draft"]
        except Exception:  # noqa: BLE001
            pass
    return {"history": hist, "payments": pays, "net_metering": f.net_metering, "insights": insights,
            "bill_month": f.bill_month}


@router.post("/bills/{bill_id}/forecast")
def forecast(bill_id: str):
    r = _result_or_404(bill_id)
    from app.batch import facts_for
    from app.reasoning.tools import q10_forecast
    res = q10_forecast(facts_for(r))
    return json.loads(json.dumps({"answer": res["draft"], "facts": res["facts"]}, default=str))


# ---------------------------------------------------------------- jobs / batch / exports
@router.get("/jobs/{job_id}", response_model=JobResponse)
def job(job_id: str):
    j = jobs.get(job_id)
    if not j:
        raise HTTPException(404, "Unknown job.")
    return _job_out(j)


@router.post("/batch/process", response_model=JobResponse)
def batch_process(req: BatchRequest):
    if req.dataset not in DATASETS:
        raise HTTPException(400, "dataset must be 'test' or 'train'.")
    s = get_settings()
    ds = s.data_dir / req.dataset
    csv_dir = s.data_dir / "test" / "csv"
    if req.dataset != "test":
        raise HTTPException(400, "Only the test dataset has CSV templates.")
    running = jobs.active_for("kind", "batch")
    if running:
        return _job_out(running)

    def work(progress):
        from app.batch import run_batch
        out = run_batch(ds / "bills", csv_dir / "level1.csv", csv_dir / "level2.csv", s.output_dir, fresh=req.fresh,
                        reuse_results=not req.fresh, progress=progress)
        problems = validate_outputs(s.output_dir, csv_dir / "level1.csv", csv_dir / "level2.csv")
        if problems:
            raise RuntimeError("Validation failed: " + "; ".join(problems[:5]))
        return out["summary"]

    return _job_out(jobs.submit("batch", work))


@router.get("/exports/status")
def export_status():
    s = get_settings()
    csv_dir = s.data_dir / "test" / "csv"
    problems = validate_outputs(s.output_dir, csv_dir / "level1.csv", csv_dir / "level2.csv")
    return {"valid": not problems, "problems": problems[:20],
            "files": {n: (s.output_dir / n).exists() for n in ("level1.csv", "level2.csv")}}


@router.get("/exports/{name}")
def export_file(name: str):
    if name not in ("level1", "level2"):
        raise HTTPException(404, "Unknown export.")
    st = export_status()
    if not st["valid"]:
        raise HTTPException(409, "CSV files are not generated or not valid yet. Run batch generation first.")
    return FileResponse(get_settings().output_dir / f"{name}.csv", media_type="text/csv", filename=f"{name}.csv")


_ = Decimal  # keep import for typing clarity
