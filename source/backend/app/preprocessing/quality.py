"""Image ingestion: validation, hashing, EXIF orientation and quality metrics."""
from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass, field

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

ALLOWED_FORMATS = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}
MAX_PIXELS = 60_000_000
MIN_SIDE = 300


class ImageValidationError(ValueError):
    pass


@dataclass
class LoadedImage:
    original_bytes: bytes          # immutable original upload
    sha256: str
    fmt: str
    mime: str
    pil: Image.Image               # EXIF-orientation-corrected RGB
    width: int
    height: int
    metrics: dict = field(default_factory=dict)

    def png_bytes(self, max_side: int | None = None) -> bytes:
        im = self.pil
        if max_side and max(im.size) > max_side:
            s = max_side / max(im.size)
            im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, format="PNG", optimize=True)
        return buf.getvalue()


def load_image(data: bytes, max_bytes: int | None = None) -> LoadedImage:
    if not data:
        raise ImageValidationError("The file is empty.")
    if max_bytes and len(data) > max_bytes:
        raise ImageValidationError(f"The file is too large ({len(data)//1024} KB; limit {max_bytes//1024} KB).")
    try:
        im = Image.open(io.BytesIO(data))
        im.verify()
        im = Image.open(io.BytesIO(data))
    except (UnidentifiedImageError, OSError, SyntaxError) as e:
        raise ImageValidationError("The file is not a readable image (PNG/JPG expected).") from e
    fmt = (im.format or "").upper()
    if fmt not in ALLOWED_FORMATS:
        raise ImageValidationError(f"Unsupported image format '{fmt}'. Upload a PNG or JPG bill image.")
    if im.width * im.height > MAX_PIXELS:
        raise ImageValidationError("The image has too many pixels to process safely.")
    im = ImageOps.exif_transpose(im).convert("RGB")
    if min(im.size) < MIN_SIDE:
        raise ImageValidationError(f"The image is too small ({im.width}x{im.height}) to read a bill reliably.")
    li = LoadedImage(original_bytes=data, sha256=hashlib.sha256(data).hexdigest(), fmt=fmt,
                     mime=ALLOWED_FORMATS[fmt], pil=im, width=im.width, height=im.height)
    li.metrics = quality_metrics(im)
    return li


def quality_metrics(im: Image.Image) -> dict:
    g = cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2GRAY)
    small = g if max(g.shape) <= 1600 else cv2.resize(g, None, fx=1600 / max(g.shape), fy=1600 / max(g.shape))
    blur = float(cv2.Laplacian(small, cv2.CV_64F).var())
    contrast = float(small.std())
    brightness = float(small.mean())
    skew = estimate_skew(small)
    return {"blur_var": round(blur, 1), "contrast": round(contrast, 1), "brightness": round(brightness, 1),
            "skew_deg": round(skew, 2), "is_blurry": blur < 60, "low_contrast": contrast < 35,
            "tilted": abs(skew) > 0.8}


def estimate_skew(gray: np.ndarray) -> float:
    """Estimate dominant text-line angle (degrees) from long near-horizontal Hough lines."""
    edges = cv2.Canny(gray, 50, 150, apertureSize=3)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 720, threshold=120,
                            minLineLength=gray.shape[1] // 4, maxLineGap=10)
    if lines is None:
        return 0.0
    angles = []
    for x1, y1, x2, y2 in np.asarray(lines).reshape(-1, 4):
        a = np.degrees(np.arctan2(y2 - y1, x2 - x1))
        if abs(a) < 15:
            angles.append(a)
    return float(np.median(angles)) if angles else 0.0
