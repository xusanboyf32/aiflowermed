"""
Ishga tushishdan oldin: bazadagi tuzilma koddagi bilan mosmi (migratsiyalar qo'llanganmi)?

Busiz nima bo'ladi: kodga yangi jadval qo'shildi (masalan, users), lekin kimdir
`alembic upgrade head` ni unutdi. Server bemalol ishga tushadi, xato esa birinchi
foydalanuvchi so'rov yuborganda "500 Internal Server Error" bo'lib chiqadi.

Bu tekshiruv bilan: server UMUMAN ishga tushmaydi va nima qilish kerakligini aniq aytadi
(fail fast). Serverda (deploy) ham xuddi shunday — eski bazaga yangi kod chiqib ketmaydi.
"""

from __future__ import annotations

from pathlib import Path

from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy.ext.asyncio import AsyncEngine

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


class SchemaOutdated(RuntimeError):
    pass


def code_heads() -> set[str]:
    """Kodda yozilgan eng oxirgi migratsiya(lar)."""
    return set(ScriptDirectory(str(MIGRATIONS_DIR)).get_heads())


async def db_heads(engine: AsyncEngine) -> set[str]:
    """Bazaga qo'llangan oxirgi migratsiya(lar) — alembic_version jadvalidan."""
    async with engine.connect() as conn:
        return set(await conn.run_sync(lambda c: MigrationContext.configure(c).get_current_heads()))


async def ensure_schema_is_current(engine: AsyncEngine) -> None:
    expected, actual = code_heads(), await db_heads(engine)
    if actual != expected:
        raise SchemaOutdated(
            f"Baza migratsiyasi eskirgan: bazada {sorted(actual) or 'hech narsa'}, "
            f"kodda {sorted(expected)}. Avval shuni bajaring:  alembic upgrade head"
        )
