"""Testlar uchun: haqiqiy kartochkalarning DRAFT nusxasi (holati qanday bo'lishidan qat'i nazar)."""

import re
import shutil
from pathlib import Path

REAL_DIR = Path("knowledge/diseases")


def draft_copy(tmp_path: Path) -> Path:
    """
    "Tasdiqlanmagan kartochka mijozga ko'rinmaydi" qoidasini tekshirish uchun.
    Haqiqiy kartochkalar keyin "approved" bo'lsa ham, bu testlar o'z ma'nosini yo'qotmaydi.
    """
    target = tmp_path / "draft_cards"
    shutil.copytree(REAL_DIR, target)
    for f in target.glob("*.yaml"):
        text = f.read_text(encoding="utf-8")
        f.write_text(re.sub(r"(?m)^status: \w+", "status: draft", text), encoding="utf-8")
    return target
