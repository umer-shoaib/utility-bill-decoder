"""Local PaddleOCR (CPU) adapter with caching.

OCR confidence is *recognition* confidence, not semantic correctness. OCR is used as independent
evidence for values proposed by the vision models (and to locate sections for targeted crops).
If PaddleOCR is unavailable or fails, the pipeline continues in degraded mode (recorded in the run).
"""
from __future__ import annotations

import os
import threading
from dataclasses import dataclass

import numpy as np
from PIL import Image

from app.cache.store import JsonCache, cache_key
from app.tracing.logger import Timer, trace

OCR_VERSION = "paddle-ppocrv5-mobile-en-v1"
os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")

_engine = None
_lock = threading.Lock()


class OCRUnavailable(RuntimeError):
    pass


@dataclass
class OCRToken:
    text: str
    score: float
    box: tuple[int, int, int, int]  # x0, y0, x1, y1 in the coordinates of the image passed in

    def to_dict(self):
        return {"text": self.text, "score": round(self.score, 3), "box": list(self.box)}


def _get_engine():
    global _engine
    if _engine is None:
        try:
            from paddleocr import PaddleOCR
        except Exception as e:  # noqa: BLE001
            raise OCRUnavailable(f"PaddleOCR not installed: {e}") from e
        _engine = PaddleOCR(lang="en", use_doc_orientation_classify=False, use_doc_unwarping=False,
                            use_textline_orientation=False, text_detection_model_name="PP-OCRv5_mobile_det",
                            text_recognition_model_name="en_PP-OCRv5_mobile_rec", enable_mkldnn=False)
    return _engine


def run_ocr(im: Image.Image, image_sha: str, variant: str = "original", fresh: bool = False,
            run_id: str = "") -> list[OCRToken]:
    cache = JsonCache("ocr")
    key = cache_key(v=OCR_VERSION, image=image_sha, variant=variant)
    if not fresh:
        hit = cache.get(key)
        if hit is not None:
            trace("ocr", run_id=run_id, cache="hit", variant=variant, tokens=len(hit))
            return [OCRToken(t["text"], t["score"], tuple(t["box"])) for t in hit]
    with _lock, Timer() as t:  # Paddle predictors are not thread-safe
        eng = _get_engine()
        res = eng.predict(np.asarray(im.convert("RGB"))[:, :, ::-1].copy())[0]
    toks = [OCRToken(str(txt), float(sc), tuple(int(v) for v in box))
            for txt, sc, box in zip(res["rec_texts"], res["rec_scores"], res["rec_boxes"]) if str(txt).strip()]
    cache.put(key, [x.to_dict() for x in toks])
    trace("ocr", run_id=run_id, cache="miss", variant=variant, tokens=len(toks), duration_ms=t.ms)
    return toks
