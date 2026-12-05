"""
Agronom o'qitish uchun tanlaydigan toifalar.

10 ta kasallik (model biladiganlari) + 2 ta maxsus:
    unknown_disease — ro'yxatda yo'q kasallik (keyinchalik yangi toifa bo'lishi mumkin)
    undetermined    — rasmdan aniqlab bo'lmaydi (o'qitishga kirmaydi)
"""

from app.domain.diseases import DISEASE_NAMES_UZ

UNKNOWN_DISEASE = "unknown_disease"
UNDETERMINED = "undetermined"

REVIEW_LABELS: dict[str, str] = {
    **DISEASE_NAMES_UZ,
    UNKNOWN_DISEASE: "🆕 Ro'yxatda yo'q kasallik",
    UNDETERMINED: "❓ Aniqlab bo'lmaydi",
}

LABEL_IDS: list[str] = list(REVIEW_LABELS)          # tugmalarda tartib raqami ishlatiladi
