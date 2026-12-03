"""Testlar uchun sun'iy rasmlar."""

import io

import numpy as np
from PIL import Image, ImageDraw

RNG = np.random.default_rng(42)


def leaf_image(size=600, leaf_box=(80, 120, 520, 480), background=(236, 234, 228)) -> Image.Image:
    """Oq qog'oz ustidagi barg: yashil ellips, ichida tekstura va jigarrang dog'lar."""
    img = Image.new("RGB", (size, size), background)
    d = ImageDraw.Draw(img)
    d.ellipse(leaf_box, fill=(62, 140, 52))
    x0, y0, x1, y1 = leaf_box
    w, h = x1 - x0, y1 - y0
    for _ in range(12 if w > 200 else 0):                   # kasallik dog'lari (katta bargda)
        cx = RNG.integers(x0 + w // 5, x1 - w // 5)
        cy = RNG.integers(y0 + h // 5, y1 - h // 5)
        r = int(RNG.integers(8, 22))
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(110, 75, 35))
    d.line((x0 + 20, (y0 + y1) // 2, x1 - 20, (y0 + y1) // 2), fill=(150, 190, 110), width=4)  # tomir
    arr = np.asarray(img, dtype=np.float32)
    arr += RNG.normal(0, 6, arr.shape)                      # kamera shovqini / barg teksturasi
    return Image.fromarray(arr.clip(0, 255).astype(np.uint8))


def to_bytes(img: Image.Image, fmt="JPEG", **kw) -> bytes:
    buf = io.BytesIO()
    img.save(buf, fmt, **kw)
    return buf.getvalue()
