"""
Rasm sifati tekshiruvi — model ishga tushishidan OLDIN.

Nega kerak?
    Model laboratoriya rasmlarida o'qitilgan: bitta barg, tekis fon, yaxshi yorug'lik.
    Xira, qorong'i yoki chalkash fonli rasmga ham model javob BERADI — lekin u javob
    noto'g'ri bo'lishi mumkin. Shuning uchun yomon rasmni modelga yubormaymiz,
    foydalanuvchiga aniq ko'rsatma qaytaramiz: "rasm xira, qaytadan oling".

Bu yerda AI yo'q — faqat oddiy o'lchovlar (numpy):
    xiralik    → Laplacian dispersiyasi (chegaralar qanchalik keskin)
    yorug'lik  → piksellar o'rtacha yorqinligi
    fon        → rasm chetlarida tuproq rangi yo'qmi (dala foni belgisi)
    barg       → yashil/sariq/jigarrang piksellar ulushi
    meva       → qizil piksellar ulushi (hozircha faqat barg qabul qilinadi)

⚠️ Chegaralar (QualityThresholds) PlantVillage rasmlarida sozlangan.
   Haqiqiy telefon rasmlari yig'ilgach, qayta sozlanadi.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from enum import Enum

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

WORK_SIZE = 384            # tekshiruvlar shu o'lchamda — tez va o'lchamdan qat'i nazar bir xil


class IssueCode(str, Enum):
    NOT_AN_IMAGE = "not_an_image"
    TOO_SMALL = "too_small"
    BLURRY = "blurry"
    TOO_DARK = "too_dark"
    TOO_BRIGHT = "too_bright"
    BUSY_BACKGROUND = "busy_background"
    NO_LEAF = "no_leaf"
    LOOKS_LIKE_FRUIT = "looks_like_fruit"


MESSAGES_UZ = {
    IssueCode.NOT_AN_IMAGE: "Fayl rasm emas yoki buzilgan. JPG yoki PNG rasm yuklang.",
    IssueCode.TOO_SMALL: "Rasm juda kichik. Telefon kamerasida to'liq o'lchamda oling.",
    IssueCode.BLURRY: "Rasm xira. Telefonni qimirlatmasdan, bargga fokus qilib qayta oling.",
    IssueCode.TOO_DARK: "Rasm juda qorong'i. Yorug'roq joyda oling.",
    IssueCode.TOO_BRIGHT: "Rasm juda yorug'. To'g'ridan-to'g'ri quyoshda emas, soyada oling.",
    IssueCode.BUSY_BACKGROUND: "Fon chalkash. Bargni uzib, oq qog'oz yoki tekis yuzaga qo'yib oling.",
    IssueCode.NO_LEAF: "Rasmda barg topilmadi yoki juda kichik. Bargni yaqinroqdan, kadrni to'ldirib oling.",
    IssueCode.LOOKS_LIKE_FRUIT: "Rasmda meva ko'rinmoqda. Hozircha faqat BARG rasmlari tahlil qilinadi.",
}


@dataclass(frozen=True)
class QualityThresholds:
    min_side: int = 224                 # px — modelning kirish o'lchami
    min_sharpness: float = 30.0          # Laplacian dispersiyasi; past = xira
    min_brightness: float = 28.0        # 0..255
    max_brightness: float = 225.0
    max_overexposed_ratio: float = 0.30  # deyarli oq (>=250) piksellar ulushi
    max_background_clutter: float = 0.35  # chetdagi fonning tuproq rangidagi ulushi
    min_leaf_ratio: float = 0.08        # o'simlik piksellari ulushi
    max_fruit_ratio: float = 0.20       # to'q qizil piksellar ulushi


@dataclass
class Issue:
    code: IssueCode
    message: str


@dataclass
class QualityReport:
    ok: bool
    issues: list[Issue] = field(default_factory=list)
    metrics: dict[str, float] = field(default_factory=dict)


# ───────────────────────── yordamchi o'lchovlar ─────────────────────────

def _to_work_size(img: Image.Image) -> np.ndarray:
    img = img.copy()
    img.thumbnail((WORK_SIZE, WORK_SIZE))
    return np.asarray(img, dtype=np.float32)          # H x W x 3, 0..255


def _gray(rgb: np.ndarray) -> np.ndarray:
    return rgb @ np.array([0.299, 0.587, 0.114], dtype=np.float32)


def sharpness(gray: np.ndarray) -> float:
    """Laplacian dispersiyasi: keskin chegaralar ko'p bo'lsa — katta, xira rasmda — kichik."""
    lap = (-4 * gray[1:-1, 1:-1]
           + gray[:-2, 1:-1] + gray[2:, 1:-1]
           + gray[1:-1, :-2] + gray[1:-1, 2:])
    return float(lap.var())


def _border(a: np.ndarray, frac: float = 0.08) -> np.ndarray:
    """Rasmning 4 ta chetidagi piksellar (barg odatda o'rtada, fon — chetlarda)."""
    h, w = a.shape[:2]
    bh, bw = max(1, int(h * frac)), max(1, int(w * frac))
    return np.concatenate([a[:bh].ravel(), a[-bh:].ravel(), a[:, :bw].ravel(), a[:, -bw:].ravel()])


def _hsv(rgb: np.ndarray):
    """RGB (0..255) → hue (0..360), saturation (0..1), value (0..1)."""
    x = rgb / 255.0
    r, g, b = x[..., 0], x[..., 1], x[..., 2]
    mx, mn = x.max(-1), x.min(-1)
    delta = mx - mn
    safe = np.where(delta == 0, 1, delta)
    hue = np.select(
        [mx == r, mx == g],
        [((g - b) / safe) % 6, (b - r) / safe + 2],
        default=(r - g) / safe + 4,
    ) * 60
    hue = np.where(delta == 0, 0, hue)
    sat = np.where(mx == 0, 0, delta / np.where(mx == 0, 1, mx))
    return hue, sat, mx


def color_masks(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(o'simlik piksellari niqobi, to'q qizil piksellar niqobi)."""
    hue, sat, val = _hsv(rgb)
    colored = (sat > 0.18) & (val > 0.12)
    plant = colored & (hue >= 15) & (hue <= 170)           # sariq-jigarrang → yashil
    red = (sat > 0.45) & (val > 0.25) & ((hue < 12) | (hue > 345))
    return plant, red


def background_clutter(rgb: np.ndarray) -> float:
    """
    Dala foni belgisi: rasm chetlaridagi FON piksellarining qancha qismi tuproq rangida
    (jigarrang, sarg'ish-qo'ng'ir).

      oq qog'oz, kulrang stol, ko'k mato, soya  → jigarrang emas  ✅ ~0
      tuproq, quruq o't, yog'och                → jigarrang       ❌ katta
    Yashil piksellar (chetga tegib turgan barg) hisobga olinmaydi.
    Barg butun kadrni egallagan bo'lsa (fon juda kam) — 0.

    Nega rang? Fonning "tekisligini" o'lchash sinab ko'rildi va ishlamadi: laboratoriya
    rasmlaridagi soyalar ham fonni "notekis" qilib ko'rsatadi. Tuproq rangi esa aniq ajraladi.
    """
    hue, sat, val = _hsv(rgb)
    green = (sat > 0.18) & (val > 0.12) & (hue >= 50) & (hue <= 170)
    earth = (sat > 0.25) & (val > 0.15) & (hue >= 8) & (hue < 50)
    is_green, is_earth = _border(green), _border(earth)
    background = ~is_green
    if background.sum() < 0.05 * background.size:
        return 0.0
    return float(is_earth[background].mean())


# ───────────────────────── asosiy funksiya ─────────────────────────

def load_image(data: bytes) -> Image.Image:
    """Baytlardan RGB rasm. Telefon rasmidagi EXIF burilishi to'g'rilanadi."""
    img = Image.open(io.BytesIO(data))
    img.load()
    img = ImageOps.exif_transpose(img)
    return img.convert("RGB")


def check_quality(data: bytes, t: QualityThresholds = QualityThresholds()) -> QualityReport:
    try:
        img = load_image(data)
    except (UnidentifiedImageError, OSError, ValueError):
        code = IssueCode.NOT_AN_IMAGE
        return QualityReport(ok=False, issues=[Issue(code, MESSAGES_UZ[code])])

    issues: list[Issue] = []

    def add(code: IssueCode):
        issues.append(Issue(code, MESSAGES_UZ[code]))

    if min(img.size) < t.min_side:
        add(IssueCode.TOO_SMALL)
        return QualityReport(ok=False, issues=issues, metrics={"min_side": float(min(img.size))})

    rgb = _to_work_size(img)
    gray = _gray(rgb)
    plant, red = color_masks(rgb)
    m = {
        "sharpness": round(sharpness(gray), 1),
        "brightness": round(float(gray.mean()), 1),
        "overexposed_ratio": round(float((gray >= 250).mean()), 3),
        "background_clutter": round(background_clutter(rgb), 3),
        "leaf_ratio": round(float(plant.mean()), 3),
        "fruit_ratio": round(float(red.mean()), 3),
    }

    if m["brightness"] < t.min_brightness:
        add(IssueCode.TOO_DARK)
    elif m["brightness"] > t.max_brightness or m["overexposed_ratio"] > t.max_overexposed_ratio:
        add(IssueCode.TOO_BRIGHT)

    if m["sharpness"] < t.min_sharpness:
        add(IssueCode.BLURRY)

    if m["fruit_ratio"] > t.max_fruit_ratio:
        add(IssueCode.LOOKS_LIKE_FRUIT)
    elif m["leaf_ratio"] < t.min_leaf_ratio:
        add(IssueCode.NO_LEAF)

    if m["background_clutter"] > t.max_background_clutter:
        add(IssueCode.BUSY_BACKGROUND)

    return QualityReport(ok=not issues, issues=issues, metrics=m)
