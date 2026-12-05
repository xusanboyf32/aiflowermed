"""
Agronom botda tanlaydigan toifalar (o'qitish uchun "to'g'ri javob").

10 ta kasallik (model biladiganlari) + 3 ta maxsus:
    unknown_disease — ro'yxatda yo'q kasallik (agronom nomi, tarifi, davolashini yozadi)
    not_tomato_leaf — rasmda pomidor bargi yo'q (kitob, mushuk, boshqa o'simlik...)
    undetermined    — rasmdan aniqlab bo'lmaydi (o'qitishga kirmaydi)
"""

from app.domain.diseases import DISEASE_NAMES_UZ

HEALTHY = "tomato_healthy"
UNKNOWN_DISEASE = "unknown_disease"
NOT_TOMATO_LEAF = "not_tomato_leaf"
UNDETERMINED = "undetermined"

SPECIAL_LABELS: dict[str, str] = {
    UNKNOWN_DISEASE: "🆕 Yangi kasallik",
    NOT_TOMATO_LEAF: "🚫 Pomidor bargi emas",
    UNDETERMINED: "❓ Aniqlab bo'lmaydi",
}

REVIEW_LABELS: dict[str, str] = {**DISEASE_NAMES_UZ, **SPECIAL_LABELS}
LABEL_IDS: list[str] = list(REVIEW_LABELS)          # tugmalarda nom emas, tartib raqami yuboriladi

# Xavflilik tartibi: birinchisi eng xavfli.
# Mijoz bir nechta rasm yuborsa va ular har xil bo'lsa — umumiy tashxis eng xavflisi bo'ladi.
SEVERITY: list[str] = [
    "tomato_late_blight",             # bir necha kunda butun ekinni nobud qiladi
    "tomato_yellow_leaf_curl_virus",  # davolab bo'lmaydi, hosil yo'qoladi
    "tomato_bacterial_spot",
    "tomato_mosaic_virus",
    "tomato_early_blight",
    "tomato_septoria_leaf_spot",
    "tomato_target_spot",
    "tomato_leaf_mold",
    "tomato_spider_mites",
]


def label_name(label: str | None) -> str | None:
    return REVIEW_LABELS.get(label, label) if label else None


def overall_label(labels: list[str]) -> str:
    """
    Har bir rasm belgisidan butun so'rov uchun bitta xulosa:
        1. ma'lum kasallik bor → eng xavflisi        (sog'lom + fitoftoroz → fitoftoroz)
        2. yangi kasallik bor  → unknown_disease
        3. sog'lom barg bor    → tomato_healthy      (sog'lom + kitob rasmi → sog'lom)
        4. hammasi barg emas   → not_tomato_leaf
        5. qolgan holat        → undetermined
    """
    if not labels:
        raise ValueError("belgilar ro'yxati bo'sh")
    for disease in SEVERITY:
        if disease in labels:
            return disease
    if UNKNOWN_DISEASE in labels:
        return UNKNOWN_DISEASE
    if HEALTHY in labels:
        return HEALTHY
    if all(label == NOT_TOMATO_LEAF for label in labels):
        return NOT_TOMATO_LEAF
    return UNDETERMINED
