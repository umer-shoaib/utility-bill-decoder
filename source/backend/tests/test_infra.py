import csv
import io
import json

import pytest
from PIL import Image

from app.cache.store import JsonCache, cache_key
from app.exports.csv_io import ExportError, validate_outputs, write_level1, write_level2
from app.extraction.normalizer import to_level1
from app.llm import client as llm
from app.preprocessing.cropping import Box, crop
from app.preprocessing.quality import ImageValidationError, load_image
from tests.conftest import raw_ke_standard


def _png(w=800, h=1000, color="white") -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), color).save(buf, format="PNG")
    return buf.getvalue()


def test_image_validation():
    with pytest.raises(ImageValidationError):
        load_image(b"not an image")
    with pytest.raises(ImageValidationError):
        load_image(b"")
    with pytest.raises(ImageValidationError):
        load_image(_png(100, 100))
    with pytest.raises(ImageValidationError):
        load_image(_png(), max_bytes=10)
    li = load_image(_png())
    assert li.width == 800 and len(li.sha256) == 64


def test_crop_maps_back_to_original():
    im = Image.new("RGB", (1000, 2000), "white")
    c = crop(im, Box(100, 200, 300, 260), pad=0.0)
    x, y = c.to_original(0, 0)
    assert abs(x - c.box.x0) < 1e-6 and abs(y - c.box.y0) < 1e-6
    x2, y2 = c.to_original(c.image.width, c.image.height)
    assert abs(x2 - c.box.x1) < 2 and abs(y2 - c.box.y1) < 2
    assert max(c.image.size) >= 1200  # small crops are upscaled


def test_cache_key_invalidation(isolated_settings):
    c = JsonCache("t")
    k1 = cache_key(model="a", prompt="p", image="h")
    k2 = cache_key(model="b", prompt="p", image="h")
    assert k1 != k2
    c.put(k1, {"x": 1})
    assert c.get(k1) == {"x": 1} and c.get(k2) is None


def test_missing_key_is_permanent(isolated_settings):
    isolated_settings.openai_api_key = None
    with pytest.raises(llm.MissingKeyError):
        llm.generate(provider="openai", model="m", prompt="hi")


def test_llm_retries_malformed_then_uses_cache(isolated_settings, monkeypatch):
    isolated_settings.openai_api_key = "test"
    isolated_settings.max_retries = 2
    calls = {"n": 0}

    def fake(model, prompt, images, schema, schema_name, system, reasoning):
        calls["n"] += 1
        return ("{not json" if calls["n"] == 1 else '{"ok": true}'), {}

    monkeypatch.setattr(llm, "_call_openai", fake)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    r = llm.generate(provider="openai", model="m", prompt="p", schema={"type": "object"})
    assert r.data == {"ok": True} and calls["n"] == 2
    r2 = llm.generate(provider="openai", model="m", prompt="p", schema={"type": "object"})
    assert r2.cached and calls["n"] == 2
    r3 = llm.generate(provider="openai", model="m", prompt="p", schema={"type": "object"}, fresh=True)
    assert not r3.cached and calls["n"] == 3


def test_rate_limit_backoff_then_success(isolated_settings, monkeypatch):
    isolated_settings.openai_api_key = "k"

    class E(Exception):
        code = 429

    seq = iter([E("rate limited"), ("hello", {})])

    def fake(*a, **k):
        v = next(seq)
        if isinstance(v, Exception):
            raise v
        return v

    monkeypatch.setattr(llm, "_call_openai", fake)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    assert llm.generate(provider="openai", model="g", prompt="x").text == "hello"


def test_auth_error_not_retried(isolated_settings, monkeypatch):
    isolated_settings.openai_api_key = "bad"

    class E(Exception):
        status_code = 401

    n = {"c": 0}

    def fake(*a, **k):
        n["c"] += 1
        raise E("invalid key")

    monkeypatch.setattr(llm, "_call_openai", fake)
    with pytest.raises(llm.LLMError) as ei:
        llm.generate(provider="openai", model="m", prompt="x")
    assert ei.value.permanent and n["c"] == 1


def _templates(tmp_path):
    l1 = tmp_path / "l1.csv"
    l1.write_text("bill_id,json\nA_1,\nB_2,\n", encoding="utf-8")
    l2 = tmp_path / "l2.csv"
    l2.write_text('bill_id,question_id,question,answer\nA_1,Q1,"Is it, really?",\nB_2,Q1,"Is it, really?",\n', encoding="utf-8")
    return l1, l2


def test_csv_round_trip_quoting(tmp_path):
    l1, l2 = _templates(tmp_path)
    line = to_level1(raw_ke_standard()).to_json_line()
    out = tmp_path / "out"
    write_level1(l1, out / "level1.csv", {"A_1": line, "B_2": line})
    write_level2(l2, out / "level2.csv", {("A_1", "Q1"): 'Yes, "quoted", ok.', ("B_2", "Q1"): "No\nnewline"})
    rows = list(csv.DictReader(open(out / "level1.csv", encoding="utf-8")))
    assert json.loads(rows[0]["json"])["provider"] == "KE"
    assert '""provider""' in (out / "level1.csv").read_text(encoding="utf-8")
    rows2 = list(csv.DictReader(open(out / "level2.csv", encoding="utf-8")))
    assert rows2[0]["answer"] == 'Yes, "quoted", ok.' and rows2[1]["answer"] == "No newline"
    assert validate_outputs(out, l1, l2) == []


def test_csv_refuses_incomplete(tmp_path):
    l1, l2 = _templates(tmp_path)
    with pytest.raises(ExportError):
        write_level1(l1, tmp_path / "x.csv", {"A_1": to_level1(raw_ke_standard()).to_json_line()})
    with pytest.raises(ExportError):
        write_level2(l2, tmp_path / "y.csv", {("A_1", "Q1"): "fine answer"})


def test_daily_quota_is_permanent():
    class E(Exception):
        code = 429

    err = llm._classify_error("openai", "g", E("Quota exceeded ... Generate content requests per day limit exceeded on Free Tier"))
    assert err.permanent
    err2 = llm._classify_error("openai", "g", E("Resource exhausted, please retry in 3s"))
    assert not err2.permanent


def test_secondary_fallback_used_on_permanent_error(isolated_settings, monkeypatch):
    from app.preprocessing.quality import load_image
    from app.workflows import extraction_graph as g

    isolated_settings.secondary_fallback = "openai:fallback-model"
    calls = []

    def fake_extract(img, provider, model, run_id="", fresh=False, **k):
        calls.append(f"{provider}:{model}")
        if model == isolated_settings.secondary_model:
            raise llm.LLMError("quota", permanent=True, provider=provider, model=model)
        return llm.LLMResult(data=raw_ke_standard(), text="", provider=provider, model=model)

    monkeypatch.setattr(g, "extract_full_image", fake_extract)
    li = load_image(_png())
    out = g.extract_secondary({"run_id": "r", "image": li, "variants": {"original": li.pil}})
    assert calls == [f"{isolated_settings.secondary_provider}:{isolated_settings.secondary_model}", "openai:fallback-model"]
    assert out["candidates"][0]["source"] == "openai:fallback-model"
    assert any("degraded" in e["error"] for e in out["errors"])


def test_disallowed_model_refused(isolated_settings):
    isolated_settings.openai_api_key = "k"
    with pytest.raises(llm.LLMError) as ei:
        llm.generate(provider="openai", model="gpt-6.2-sol", prompt="x")
    assert ei.value.permanent and "allowed" in str(ei.value)


def test_configured_models_are_allowed(isolated_settings):
    s = isolated_settings
    allowed = set(s.allowed_models.split(","))
    used = [s.primary_model, s.secondary_model, s.tiebreak_model, s.verifier_model, s.reasoning_model] + [
        f.split(":", 1)[1] for f in (s.primary_fallback, s.secondary_fallback, s.tiebreak_fallback) if f]
    assert set(used) <= allowed
