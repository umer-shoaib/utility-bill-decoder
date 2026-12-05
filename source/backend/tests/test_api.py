import io
import time

from fastapi.testclient import TestClient
from PIL import Image

import app.service as service
from tests.conftest import raw_ke_standard


def _client():
    from app.main import app
    return TestClient(app)


def _png(w=900, h=1200) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), "white").save(buf, format="PNG")
    return buf.getvalue()


def test_health():
    r = _client().get("/api/health")
    assert r.status_code == 200 and "models" in r.json()


def test_upload_rejects_non_image():
    r = _client().post("/api/bills/upload", files={"file": ("x.png", b"hello", "image/png")})
    assert r.status_code == 400 and "readable image" in r.json()["error"]["message"]


def test_unknown_bill_and_bad_id():
    c = _client()
    assert c.get("/api/bills/nope").status_code == 404
    assert c.get("/api/bills/..%2F..%2Fetc").status_code in (400, 404)


def test_upload_process_ask_flow(monkeypatch):
    """Upload -> process (graph mocked at the service boundary) -> get -> ask (deterministic tool) -> evidence."""
    c = _client()
    up = c.post("/api/bills/upload", files={"file": ("my bill.png", _png(), "image/png")})
    assert up.status_code == 200
    bid = up.json()["bill_id"]
    assert bid.startswith("my_bill-")
    assert c.get(up.json()["image_url"]).status_code == 200

    def fake_graph_stream(state, stream_mode="values"):
        yield {**state, "level1": {}, "resolved_raw": raw_ke_standard(), "decisions": [], "rules": [], "unresolved": [],
               "classification": {"net_metering": False, "net_metering_evidence": [], "profile": "ke_standard"},
               "candidates": [{"source": "fake:model", "role": "primary", "variant": "original", "raw": raw_ke_standard()}],
               "stages": [{"stage": "finalize"}], "errors": []}

    class G:
        stream = staticmethod(fake_graph_stream)

    monkeypatch.setattr(service, "get_graph", lambda: G)
    job = c.post(f"/api/bills/{bid}/process").json()
    for _ in range(100):
        j = c.get(f"/api/jobs/{job['id']}").json()
        if j["status"] in ("succeeded", "failed"):
            break
        time.sleep(0.05)
    assert j["status"] == "succeeded", j
    b = c.get(f"/api/bills/{bid}").json()
    assert b["level1"]["provider"] == "KE" and b["level1"]["charges"]
    a = c.post(f"/api/bills/{bid}/ask", json={"question": "Which month in the last 12 months had the highest units consumed?"})
    assert a.status_code == 200 and "July 2025" in a.json()["answer"]
    assert c.get(f"/api/bills/{bid}/evidence").status_code == 200
    an = c.get(f"/api/bills/{bid}/analytics").json()
    assert len(an["history"]) == 13


def test_exports_blocked_until_valid():
    r = _client().get("/api/exports/level1")
    assert r.status_code == 409
