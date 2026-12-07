"""
Ilova sozlamalari — muhit o'zgaruvchilaridan (.env) o'qiladi.

Nega kodga yozib qo'ymaymiz?
    Kompyuteringizda, serverda va testlarda qiymatlar har xil bo'ladi
    (model yo'li, chegaralar). Kodni o'zgartirmasdan, faqat .env orqali sozlanadi.
"""

from functools import lru_cache

from pydantic import field_validator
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
    # To'liq manzil berilsa — alohida qiymatlar o'rniga shu ishlatiladi (testlar, Docker, server)
    database_url_override: str | None = None
    # Ishga tushishda baza migratsiyasi koddagi bilan mosligini tekshirish (fail fast).
    # Faqat testlarda o'chiriladi — ular jadvallarni migratsiyasiz yaratadi.
    check_migrations: bool = True

    # Yuklangan rasmlar saqlanadigan papka (keyinchalik S3/MinIO)
    storage_dir: str = "storage"

    # Bilim bazasi: kasallik kartochkalari (tarif, belgilar, davolash)
    knowledge_dir: str = "knowledge/diseases"
    # Mijozga faqat agronom tasdiqlagan (approved) kartochka ko'rsatiladi.
    # true — qoralamalar ham ko'rinadi. FAQAT o'z kompyuteringizda sinash uchun!
    show_draft_cards: bool = False

    # Auth. Kalit .env da — kodga/gitga yozilmaydi. Kamida 32 belgi.
    #   python -c "import secrets; print(secrets.token_urlsafe(48))"
    jwt_secret: str = ""
    access_token_minutes: int = 15
    refresh_token_days: int = 3
    # Urinishlarni cheklash (app/auth/throttle.py da batafsil)
    login_max_failures: int = 10          # username + IP: shuncha xato → qulf
    login_lock_hours: int = 24            # qulf muddati (oyna ham shuncha)
    login_ip_max_failures: int = 100      # bitta IP'dan umuman (CGNAT — shuning uchun yumshoq)
    login_ip_lock_minutes: int = 60
    register_ip_max_per_hour: int = 10    # bitta IP'dan soatiga yangi hisoblar
    # Refresh cookie faqat HTTPS orqali yuborilsin. Lokal http://127.0.0.1 da sinash uchun — false.
    cookie_secure: bool = True
    # Frontend boshqa manzildan (masalan, http://localhost:5173) murojaat qilsa — uning manzili shu ro'yxatda
    # bo'lishi shart. .env: AIFM_CORS_ORIGINS=["http://localhost:5173"]. Bo'sh — CORS o'chiq (bitta domen).
    cors_origins: list[str] = []

    # LLM (chat). Kalitlar .env da. Asosiy provayder ishlamasa — zaxiraga o'tiladi.
    llm_provider: str = "groq"                # groq | gemini | fake (sinov, internetsiz)
    llm_fallback: str = ""                    # zaxira provayder (vergul bilan); hozircha yo'q
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"
    gemini_thinking_level: str = "low"        # minimal | low | medium | high; "" — model sukuti
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    groq_reasoning_effort: str = "low"        # low | medium | high; "" — yubormaslik
    llm_timeout_seconds: float = 45.0         # ikki bo'lak orasida eng uzoq kutish (o'ylash ham shu ichida)
    llm_max_output_tokens: int = 1024
    chat_daily_limit: int = 30            # bitta foydalanuvchi kuniga nechta savol (Toshkent vaqti, 00:00)

    # Telegram bot (agronom). Qiymatlar .env da — token hech qachon kodga yozilmaydi.
    telegram_bot_token: str = ""
    agronomist_chat_ids: str = ""         # vergul bilan: "123456789,987654321"
    notify_interval_seconds: int = 10     # bot har necha soniyada yangi so'rovlarni tekshiradi

    @property
    def agronomist_ids(self) -> set[int]:
        return {int(x) for x in self.agronomist_chat_ids.replace(" ", "").split(",") if x}

    @field_validator("cors_origins")
    @classmethod
    def _no_wildcard_origin(cls, origins: list[str]) -> list[str]:
        # Cookie (refresh token) bilan "*" ishlamaydi va xavfli: har qanday sayt foydalanuvchi nomidan so'rov
        # yubora olardi. Faqat aniq manzillar.
        if "*" in origins:
            raise ValueError("AIFM_CORS_ORIGINS: '*' mumkin emas — aniq manzil yozing (http://localhost:5173)")
        return [o.rstrip("/") for o in origins]

    @property
    def database_url(self) -> str:
        """
        Alohida qiymatlardan ulanish manzilini yig'adi.
        URL.create paroldagi maxsus belgilarni (@ : / # %) o'zi to'g'ri kodlaydi —
        qo'lda yozilgan manzilda ular manzilni buzib qo'yardi.
        """
        if self.database_url_override:
            return self.database_url_override
        return URL.create(
            "postgresql+asyncpg",
            username=self.db_user, password=self.db_password,
            host=self.db_host, port=self.db_port, database=self.db_name,
        ).render_as_string(hide_password=False)


@lru_cache
def get_settings() -> Settings:
    return Settings()
