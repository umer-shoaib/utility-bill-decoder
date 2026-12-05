"""Conservative image variants. The original is never modified; variants are derived copies.

Enhancement is applied only when quality metrics say it is useful, and avoids binarisation by default
(thresholding destroys minus signs, decimal points and thin Urdu strokes).
"""
from __future__ import annotations

import cv2
import numpy as np
from PIL import Image

from app.preprocessing.quality import LoadedImage

PREPROCESS_VERSION = "pre-v1"


def deskew(im: Image.Image, angle: float) -> tuple[Image.Image, np.ndarray]:
    """Rotate by -angle around the centre (expanding canvas). Returns image and 2x3 affine matrix
    (original -> deskewed) so coordinates can be mapped back."""
    arr = np.asarray(im)
    h, w = arr.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    cos, sin = abs(M[0, 0]), abs(M[0, 1])
    nw, nh = int(h * sin + w * cos), int(h * cos + w * sin)
    M[0, 2] += nw / 2 - w / 2
    M[1, 2] += nh / 2 - h / 2
    out = cv2.warpAffine(arr, M, (nw, nh), flags=cv2.INTER_CUBIC, borderValue=(255, 255, 255))
    return Image.fromarray(out), M


def clahe(im: Image.Image) -> Image.Image:
    lab = cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2LAB)
    l, a, b = cv2.split(lab)
    l = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(l)
    return Image.fromarray(cv2.cvtColor(cv2.merge((l, a, b)), cv2.COLOR_LAB2RGB))


def sharpen(im: Image.Image) -> Image.Image:
    arr = np.asarray(im)
    blur = cv2.GaussianBlur(arr, (0, 0), 1.2)
    return Image.fromarray(cv2.addWeighted(arr, 1.5, blur, -0.5, 0))


def upscale(im: Image.Image, min_long_side: int = 2000) -> Image.Image:
    if max(im.size) >= min_long_side:
        return im
    s = min_long_side / max(im.size)
    return im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)


def build_variants(li: LoadedImage) -> dict[str, Image.Image]:
    """Return named variants. 'original' is always present."""
    m = li.metrics
    v: dict[str, Image.Image] = {"original": li.pil}
    base = li.pil
    if m.get("tilted"):
        base, _ = deskew(li.pil, m["skew_deg"])
        v["deskewed"] = base
    enhanced = base
    if m.get("low_contrast") or m.get("is_blurry") or max(li.pil.size) < 1400:
        enhanced = sharpen(clahe(upscale(base)))
        v["enhanced"] = enhanced
    return v
