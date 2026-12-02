"""
Rasm sifati tekshiruvi uchun testlar.

Sun'iy rasmlar yasaymiz: oq qog'ozdagi "barg" (yashil ellips + jigarrang dog'lar + tekstura),
keyin uni ataylab buzamiz (xira, qorong'i, tuproq foni...) va tekshiruv buni ushlaydimi — ko'ramiz.
"""

import io
from pathlib import Path
import random

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter

from app.ai.vision.quality import (
    MESSAGES_UZ,
    IssueCode,
    check_quality,
    load_image,
)

RNG = np.random.default_rng(42)


# ───────────────────────── sun'iy rasmlar ─────────────────────────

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


def codes(report) -> set[IssueCode]:
    return {i.code for i in report.issues}


# ───────────────────────── yaxshi rasm ─────────────────────────

def test_good_leaf_photo_passes():
    r = check_quality(to_bytes(leaf_image()))
    assert r.ok, r.issues
    assert r.issues == []
    assert set(r.metrics) >= {"sharpness", "brightness", "leaf_ratio", "background_clutter"}


def test_leaf_filling_the_frame_passes():
    """Barg butun kadrni egallab, chetlarga tegib tursa — bu yaxshi rasm, fon xatosi bo'lmasligi kerak."""
    r = check_quality(to_bytes(leaf_image(leaf_box=(-60, -60, 660, 660))))
    assert r.ok, r.issues


# ───────────────────────── yomon rasmlar ─────────────────────────

def test_blurry_photo_is_rejected():
    blurry = leaf_image().filter(ImageFilter.GaussianBlur(6))
    assert IssueCode.BLURRY in codes(check_quality(to_bytes(blurry)))


def test_dark_photo_is_rejected():
    dark = Image.fromarray((np.asarray(leaf_image(), dtype=np.float32) * 0.12).astype(np.uint8))
    assert IssueCode.TOO_DARK in codes(check_quality(to_bytes(dark)))


def test_overexposed_photo_is_rejected():
    arr = np.asarray(leaf_image(background=(255, 255, 255)), dtype=np.float32) * 1.9
    bright = Image.fromarray(arr.clip(0, 255).astype(np.uint8))
    assert IssueCode.TOO_BRIGHT in codes(check_quality(to_bytes(bright)))


def test_soil_background_is_rejected():
    """Dalada, tuproq ustida olingan rasm."""
    soil = (np.array([120, 85, 55], dtype=np.float32) * RNG.uniform(0.6, 1.4, (600, 600, 1))
            + RNG.normal(0, 15, (600, 600, 3))).clip(0, 255).astype(np.uint8)
    img = Image.fromarray(soil)
    img.paste(leaf_image(size=300, leaf_box=(20, 40, 280, 260)).crop((20, 40, 280, 260)), (170, 180))
    assert IssueCode.BUSY_BACKGROUND in codes(check_quality(to_bytes(img)))


def test_tiny_leaf_far_away_is_rejected():
    r = check_quality(to_bytes(leaf_image(leaf_box=(280, 290, 320, 315))))
    assert IssueCode.NO_LEAF in codes(r)


def test_no_leaf_at_all_is_rejected():
    paper = Image.fromarray((np.full((600, 600, 3), 235.0) + RNG.normal(0, 6, (600, 600, 3)))
                            .clip(0, 255).astype(np.uint8))
    assert IssueCode.NO_LEAF in codes(check_quality(to_bytes(paper)))


def test_tomato_fruit_is_rejected_with_leaf_only_message():
    img = Image.new("RGB", (600, 600), (236, 234, 228))
    ImageDraw.Draw(img).ellipse((120, 120, 480, 480), fill=(200, 30, 25))   # qizil pomidor
    arr = (np.asarray(img, dtype=np.float32) + RNG.normal(0, 6, (600, 600, 3))).clip(0, 255)
    r = check_quality(to_bytes(Image.fromarray(arr.astype(np.uint8))))

    assert IssueCode.LOOKS_LIKE_FRUIT in codes(r)
    assert IssueCode.NO_LEAF not in codes(r)        # ikkita chalkash xabar emas, bitta aniq xabar


def test_small_image_is_rejected():
    r = check_quality(to_bytes(leaf_image().resize((120, 120))))
    assert codes(r) == {IssueCode.TOO_SMALL}


@pytest.mark.parametrize("data", [b"", b"bu rasm emas", b"\x89PNG\r\n\x1a\n buzilgan"])
def test_not_an_image_is_rejected(data):
    r = check_quality(data)
    assert not r.ok
    assert codes(r) == {IssueCode.NOT_AN_IMAGE}


# ───────────────────────── formatlar ─────────────────────────

def test_png_with_transparency_works():
    rgba = leaf_image().convert("RGBA")
    assert check_quality(to_bytes(rgba, "PNG")).ok


def test_grayscale_does_not_crash():
    r = check_quality(to_bytes(leaf_image().convert("L")))
    assert IssueCode.NO_LEAF in codes(r)              # rangsiz rasmda yashil barg yo'q


def test_phone_exif_rotation_is_applied():
    """Telefon rasmni yon tomonga saqlab, 'burish kerak' degan belgi (EXIF) qo'yadi."""
    img = leaf_image().resize((800, 600))
    exif = Image.Exif()
    exif[0x0112] = 6                                   # Orientation: 90° burilgan
    loaded = load_image(to_bytes(img, exif=exif))
    assert loaded.size == (600, 800)


def test_every_issue_has_uzbek_message():
    for code in IssueCode:
        assert MESSAGES_UZ.get(code), f"{code} uchun xabar yo'q"


# ───────────────────────── haqiqiy rasmlar (bo'lsa) ─────────────────────────

REAL_TEST_DIR = Path("ml/data/processed/tomato_leaf/test")


@pytest.mark.skipif(not REAL_TEST_DIR.exists(), reason="dataset yuklanmagan (CI'da yo'q)")
def test_real_plantvillage_photos_mostly_pass():
    """
    Kalibrlash testi: model o'qitilgan rasmlarning deyarli hammasi tekshiruvdan o'tishi kerak.
    Aks holda tekshiruv yaxshi rasmlarni ham rad etib, foydalanuvchini bezor qiladi.
    """
    files = sorted(REAL_TEST_DIR.rglob("*.[jJ][pP][gG]"))
    random.Random(0).shuffle(files)
    sample = files[:300]
    rejected = [f for f in sample if not check_quality(f.read_bytes()).ok]
    assert len(rejected) / len(sample) < 0.03, f"{len(rejected)} / {len(sample)} rad etildi"
