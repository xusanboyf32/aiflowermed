"""
Rasmlarni diskda saqlash.

Bazada rasmning o'zi emas, faqat MANZILI turadi (storage_path). Sabab: rasm 1–5 MB,
bazaga yozilsa u tez kattalashadi, zaxira nusxa olish sekinlashadi.
Keyinchalik serverda bu sinf o'rniga S3/MinIO versiyasi qo'yiladi — interfeysi bir xil.

⚠️ Xavfsizlik: fayl nomi foydalanuvchidan kelgan nomdan YASALMAYDI.
   "../../app/main.py" kabi nom bilan serverdagi boshqa faylning ustiga yozib yuborish
   (path traversal) mumkin bo'lardi. Nom faqat tashxis ID'si va tartib raqamidan iborat.
"""

from __future__ import annotations

import uuid
from pathlib import Path

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


class LocalImageStorage:
    def __init__(self, root: str | Path):
        self.root = Path(root)

    @staticmethod
    def _extension(original_filename: str | None) -> str:
        ext = Path(original_filename or "").suffix.lower()
        return ".jpg" if ext == ".jpeg" else ext if ext in ALLOWED_EXTENSIONS else ".bin"

    def save(self, diagnosis_id: uuid.UUID, position: int, data: bytes,
             original_filename: str | None = None) -> str:
        """Rasmni yozadi va nisbiy manzilni qaytaradi: diagnoses/<id>/<tartib>.jpg"""
        relative = f"diagnoses/{diagnosis_id}/{position}{self._extension(original_filename)}"
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return relative

    def read(self, relative: str) -> bytes:
        path = (self.root / relative).resolve()
        if self.root.resolve() not in path.parents:
            raise ValueError(f"Ruxsat etilmagan manzil: {relative}")
        return path.read_bytes()
