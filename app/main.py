"""
FastAPI ilovasi.

Ishga tushirish:
    uvicorn app.main:app --reload
Hujjat (Swagger):
    http://127.0.0.1:8000/docs
"""

import logging
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi.middleware.cors import CORSMiddleware
from fastapi import FastAPI, Request
from fastapi.openapi.utils import get_openapi

from app.ai.vision.classifier import LeafClassifier
from app.api.errors import error
from app.api.v1.auth import router as auth_router
from app.api.v1.conversations import router as conversations_router
from app.api.v1.notifications import router as notifications_router
from app.api.v1.diagnoses import router as diagnoses_router
from app.auth.cookies import clear_refresh_cookie
from app.auth.service import AuthService, Limits
from app.auth.throttle import Rule
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.schema_check import ensure_schema_is_current
from app.db.session import make_engine, make_session_factory
from app.domain.labels import SEVERITY
from app.i18n.localize import Script
from app.knowledge.cards import KnowledgeBase
from app.knowledge.search import CardSearch
from app.llm.factory import build_llm
from app.services.diagnosis_service import DiagnosisService
from app.storage.local import LocalImageStorage

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s")
log = logging.getLogger("app")


def _mark_binary_fields(node) -> None:
    """
    Swagger UI (/docs) ro'yxat ko'rinishidagi fayl maydoni uchun "Choose File" tugmasini
    faqat `format: binary` bo'lsa chizadi. FastAPI esa OpenAPI 3.1 bo'yicha
    `contentMediaType` yozadi — natijada fayl o'rniga matn maydoni chiqadi.
    Shu belgini qo'shib, /docs'da fayl tanlash tugmasini qaytaramiz (API'ning o'ziga ta'siri yo'q).
    """
    if isinstance(node, dict):
        if node.get("type") == "string" and node.get("contentMediaType") == "application/octet-stream":
            node["format"] = "binary"
        for value in node.values():
            _mark_binary_fields(value)
    elif isinstance(node, list):
        for value in node:
            _mark_binary_fields(value)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # JWT kaliti bo'lmasa — darhol to'xtaymiz (fail fast), aniq ko'rsatma bilan
        lock = timedelta(hours=settings.login_lock_hours)
        ip_lock = timedelta(minutes=settings.login_ip_lock_minutes)
        limits = Limits(
            login=Rule("login", settings.login_max_failures, lock, lock),
            login_ip=Rule("login_ip", settings.login_ip_max_failures, ip_lock, ip_lock),
            register_ip=Rule("register_ip", settings.register_ip_max_per_hour, timedelta(hours=1),
                             timedelta(hours=1)),
        )
        app.state.auth_service = AuthService(settings.jwt_secret, settings.access_token_minutes,
                                             settings.refresh_token_days, limits)
        # Ilova ishga tushganda — model BIR MARTA xotiraga yuklanadi (~0.5 s).
        # Har so'rovda yuklansa, har bir javob sekin bo'lardi.
        classifier = LeafClassifier(settings.model_passport, min_confidence=settings.min_confidence,
                                    priority=SEVERITY)
        storage = LocalImageStorage(settings.storage_dir)

        # Kartochkalar ham bir marta o'qiladi. YAML'da xato bo'lsa — ilova ishga tushmaydi (fail fast)
        knowledge = KnowledgeBase.load(settings.knowledge_dir, show_drafts=settings.show_draft_cards)
        if missing := knowledge.missing(classifier.classes):
            log.warning("kartochkasi yo'q toifalar (mijozga tavsiya chiqmaydi): %s", missing)
        approved = sum(c.approved for c in knowledge.cards.values())
        log.info("kartochkalar: %d ta, tasdiqlangan %d ta, qoralamalar ko'rinadimi: %s",
                 len(knowledge.cards), approved, settings.show_draft_cards)
        if settings.show_draft_cards:
            log.warning("AIFM_SHOW_DRAFT_CARDS=true — tekshirilmagan kartochkalar mijozga ko'rinadi!")

        app.state.diagnosis_service = DiagnosisService(classifier, storage, knowledge)
        # Chat uchun qidiruv (RAG) — faqat mijozga ko'rinadigan kartochkalar bo'yicha
        app.state.card_search = CardSearch(knowledge.visible())
        app.state.model_name = classifier.passport.name
        log.info("model yuklandi: %s (%d toifa)", classifier.passport.name, len(classifier.classes))

        # Baza: ulanishlar hovuzi (pool) bir marta yaratiladi, so'rovlar undan ulanish oladi
        engine = make_engine(settings.database_url)
        if settings.check_migrations:
            try:
                await ensure_schema_is_current(engine)    # eski baza bilan umuman ishga tushmaymiz
            except Exception:
                await engine.dispose()
                raise
        app.state.session_factory = make_session_factory(engine)
        # LLM (chat uchun). Kalit bo'lmasa ham ilova ishga tushadi — tashxis LLM'siz ishlaydi
        app.state.llm = build_llm(settings)
        app.state.llm_max_tokens = settings.llm_max_output_tokens
        app.state.chat_daily_limit = settings.chat_daily_limit
        log.info("LLM: %s", " → ".join(app.state.llm.names) or "yo'q")
        yield
        await app.state.llm.aclose()                # HTTP ulanishlarni yopish
        await engine.dispose()                      # ulanishlarni toza yopish
        log.info("ilova to'xtadi")

    app = FastAPI(title="aiflowermed API", version="0.1.0", lifespan=lifespan)
    app.dependency_overrides[get_settings] = lambda: settings
    if settings.cors_origins:
        # Frontend boshqa manzilda (dev: Vite localhost:5173). allow_credentials — refresh cookie uchun.
        app.add_middleware(
            CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True,
            allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type"],
            expose_headers=["Retry-After"],          # 429 da frontend qachon qayta urinishni bilsin
            max_age=600)
    app.include_router(diagnoses_router, prefix="/api/v1")
    app.include_router(auth_router, prefix="/api/v1")
    app.include_router(conversations_router, prefix="/api/v1")
    app.include_router(notifications_router, prefix="/api/v1")

    @app.exception_handler(AppError)
    async def app_error(request: Request, e: AppError):
        """Hamma AppError (auth, chat...) — umumiy {code, message} shaklida; ?script=cyrl bo'lsa kirillda."""
        script = Script.CYRL if request.query_params.get("script") == "cyrl" else Script.LATN
        response = error(e.status_code, e.code, e.message, script=script)
        if e.status_code == 401:
            response.headers["WWW-Authenticate"] = "Bearer"     # HTTP standarti talab qiladi
        if e.retry_after is not None:                           # 429: brauzer/frontend qachon urinishni biladi
            response.headers["Retry-After"] = str(e.retry_after)
        if e.clear_cookie:                                      # yaroqsiz refresh cookie brauzerda qolmasin
            clear_refresh_cookie(response, settings.cookie_secure)
        return response

    def openapi():
        if app.openapi_schema is None:
            schema = get_openapi(title=app.title, version=app.version, routes=app.routes)
            _mark_binary_fields(schema)
            app.openapi_schema = schema
        return app.openapi_schema

    app.openapi = openapi

    @app.get("/health", tags=["system"])
    async def health():
        return {"status": "ok", "model": app.state.model_name}

    return app


app = create_app()
