"""
Ilova sozlamalari — muhit o'zgaruvchilaridan (.env) o'qiladi.

Nega kodga yozib qo'ymaymiz?
    Kompyuteringizda, serverda va testlarda qiymatlar har xil bo'ladi
    (model yo'li, chegaralar). Kodni o'zgartirmasdan, faqat .env orqali sozlanadi.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="AIFM_", extra="ignore")

    app_name: str = "aiflowermed"
    model_passport: str = "models/tomato_leaf_v1.json"
    min_confidence: float = 0.70          # bundan past → agronomga
    max_images: int = 5
    max_upload_mb: float = 10.0           # bitta rasm uchun


@lru_cache
def get_settings() -> Settings:
    return Settings()
