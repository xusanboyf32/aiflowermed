"""
Ilova sozlamalari — muhit o'zgaruvchilaridan (.env) o'qiladi.

Nega kodga yozib qo'ymaymiz?
    Kompyuteringizda, serverda va testlarda qiymatlar har xil bo'ladi
    (model yo'li, chegaralar). Kodni o'zgartirmasdan, faqat .env orqali sozlanadi.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="AIFM_", extra="ignore")

    app_name: str = "aiflowermed"
    model_passport: str = "models/tomato_leaf_v1.json"
    min_confidence: float = 0.70          # bundan past → agronomga
    max_images: int = 5
    max_upload_mb: float = 10.0           # bitta rasm uchun

    # PostgreSQL — haqiqiy qiymatlar .env faylida (parol gitga tushmasligi uchun)
    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "aiflowermed"
    db_user: str = "aiflowermed"
    db_password: str = ""

    @property
    def database_url(self) -> str:
        """
        Alohida qiymatlardan ulanish manzilini yig'adi.
        URL.create paroldagi maxsus belgilarni (@ : / # %) o'zi to'g'ri kodlaydi —
        qo'lda yozilgan manzilda ular manzilni buzib qo'yardi.
        """
        return URL.create(
            "postgresql+asyncpg",
            username=self.db_user, password=self.db_password,
            host=self.db_host, port=self.db_port, database=self.db_name,
        ).render_as_string(hide_password=False)


@lru_cache
def get_settings() -> Settings:
    return Settings()
