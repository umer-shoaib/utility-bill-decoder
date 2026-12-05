"""Crop utility with padding/upscaling and coordinate mapping back to the original image."""
from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import Image


@dataclass(frozen=True)
class Box:
    """Box in original-image pixel coordinates (x0, y0, x1, y1)."""
    x0: float
    y0: float
    x1: float
    y1: float

    @classmethod
    def from_fractions(cls, w: int, h: int, fx0: float, fy0: float, fx1: float, fy1: float) -> "Box":
        return cls(fx0 * w, fy0 * h, fx1 * w, fy1 * h)

    def pad(self, w: int, h: int, frac: float = 0.03) -> "Box":
        px, py = (self.x1 - self.x0) * frac + 8, (self.y1 - self.y0) * frac + 8
        return Box(max(0, self.x0 - px), max(0, self.y0 - py), min(w, self.x1 + px), min(h, self.y1 + py))

    def as_int(self) -> tuple[int, int, int, int]:
        return int(self.x0), int(self.y0), int(round(self.x1)), int(round(self.y1))


@dataclass
class Crop:
    image: Image.Image
    box: Box          # in original coords
    scale: float      # crop pixel = (orig - box.x0) * scale

    def to_original(self, x: float, y: float) -> tuple[float, float]:
        return self.box.x0 + x / self.scale, self.box.y0 + y / self.scale

    def png_bytes(self) -> bytes:
        buf = io.BytesIO()
        self.image.save(buf, format="PNG")
        return buf.getvalue()


def crop(im: Image.Image, box: Box, pad: float = 0.03, min_long_side: int = 1200, max_long_side: int = 2400) -> Crop:
    b = box.pad(im.width, im.height, pad)
    c = im.crop(b.as_int())
    long_side = max(c.size)
    scale = 1.0
    if long_side < min_long_side:
        scale = min_long_side / long_side
    elif long_side > max_long_side:
        scale = max_long_side / long_side
    if scale != 1.0:
        c = c.resize((max(1, round(c.width * scale)), max(1, round(c.height * scale))), Image.LANCZOS)
    x0, y0, _, _ = b.as_int()
    return Crop(image=c, box=Box(x0, y0, b.x1, b.y1), scale=scale)
