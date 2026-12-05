"""
Agronom javobi — Telegram'dan ham, bazadan ham mustaqil oddiy ma'lumot.

Bot shu shaklni to'ldiradi → ReviewFlow tekshiradi → Repository bazaga yozadi.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.labels import overall_label


@dataclass(frozen=True)
class NewDiseaseInput:
    """Ro'yxatda yo'q kasallik: agronom yozgan ma'lumot (keyin to'liq kartochkaga aylanadi)."""
    name: str
    description: str
    treatment: str


@dataclass(frozen=True)
class ReviewInput:
    image_labels: list[str]                 # har bir rasm uchun belgi, yuklangan tartibda
    note: str | None = None                 # qisqa izoh (ixtiyoriy) — shu rasmga xos gap
    new_disease: NewDiseaseInput | None = None
    reviewer_id: int | None = None          # qaysi agronom javob berdi (Telegram ID)

    @property
    def overall(self) -> str:
        return overall_label(self.image_labels)
