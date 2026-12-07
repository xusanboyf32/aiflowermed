"""
Savol yuborish → LLM javobi so'zma-so'z (SSE oqimi).

Oqim (har bir hodisa — "event: <nomi>\\ndata: <json>\\n\\n"):
    start  {"user_message_id", "assistant_message_id",
            "diagnosis": {...}}                ← faqat rasm yuborilganda: model natijasi (darhol ko'rsatish uchun)
    delta  {"text": "Fitoftoroz "}            ← ko'p marta
    done   {"message_id", "provider", "model", "input_tokens", "output_tokens", "latency_ms",
            "sources": [{"id", "name"}],     ← javob qaysi kartochkalarga tayangan (RAG)
            "doses": [{...}]}                ← rasmiy dozalar (faqat "qancha/qanday ishlataman" so'ralganda)
    error  {"code", "message"}                ← done o'rniga, agar LLM ishlamasa

Nega oqim davomida ALOHIDA baza sessiyasi:
    Endpoint funksiyasi StreamingResponse'ni qaytarib bo'ladi — so'rovga berilgan sessiya yopiladi,
    javob esa hali yozilmoqda. Shuning uchun oqim o'z sessiyasini ochadi va yakunda javobni saqlaydi.

Mijoz oqim o'rtasida chiqib ketsa (sahifani yopsa) — shu paytgacha yozilgan qism "failed" bo'lib saqlanadi
(xabar "streaming" holatida abadiy osilib qolmaydi).
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import uuid
from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone

from fastapi.concurrency import run_in_threadpool
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.chat.findings import Finding, finding_for
from app.chat.intents import asks_doses, asks_treatment, pick_doses
from app.chat.limits import Usage, day_bounds, limit_message
from app.chat.prompt import (
    AGRONOMIST_KNOWLEDGE,
    DOSES_LATER,
    DOSES_UNKNOWN,
    PHOTO_PLACEHOLDER,
    PRODUCTS_LATER,
    PRODUCTS_NOW,
    build_messages,
    diagnosis_block,
    doses_shown,
    photo_question,
)
from app.chat.service import DEFAULT_TITLE, not_found
from app.core.errors import AppError
from app.db.models import Conversation, Diagnosis, Message, MessageRole, MessageStatus, User
from app.knowledge.cards import DiseaseCard, Dose, KnowledgeBase
from app.knowledge.search import CardSearch
from app.llm.base import LLMError, StreamEnd, TextDelta
from app.llm.fallback import FallbackLLM
from app.repositories.conversation_repo import CLIENT_DISCONNECTED, ConversationRepository
from app.repositories.diagnosis_repo import DiagnosisRepository
from app.services.diagnosis_service import DiagnosisService, UploadedImage

log = logging.getLogger("chat")

CONTENT_MAX = 2000
TITLE_FROM_QUESTION = 60

# Mijozga — tushunarli, o'zbekcha. Texnik tafsilot faqat logda.
ERROR_MESSAGES = {
    "rate_limited": "Hozir so'rovlar juda ko'p. Bir daqiqadan keyin qayta urinib ko'ring.",
    "overloaded": "AI xizmati hozir band. Birozdan keyin qayta urinib ko'ring.",
    "unavailable": "AI xizmatiga ulanib bo'lmadi. Birozdan keyin qayta urinib ko'ring.",
    "interrupted": "Javob yozilayotganda aloqa uzildi. Savolni qayta yuboring.",
    "blocked": "Bu savolga javob bera olmayman. Iltimos, savolni boshqacha yozing.",
}
DEFAULT_ERROR = "Javob berishda xatolik yuz berdi. Birozdan keyin qayta urinib ko'ring."

# Savol va javob bir xil vaqt bilan saqlanmasin (tarixda tartib aniq bo'lsin): javob 1 mikrosekund keyin
_TICK = timedelta(microseconds=1)


def clean_content(content: str) -> str:
    content = (content or "").strip()
    if not content:
        raise AppError(422, "empty_message", "Xabar bo'sh bo'lmasin.")
    if len(content) > CONTENT_MAX:
        raise AppError(422, "message_too_long", f"Xabar {CONTENT_MAX} belgidan oshmasin.")
    return content


def plan_answer(card: DiseaseCard | None, question: str) -> tuple[list[Dose], tuple[str, ...]]:
    """
    Savolga qarab: qaysi dozalar ko'rsatiladi va LLM'ga preparat/doza bo'yicha qanday ko'rsatma.
    card — kasallik ANIQ bo'lsa (rasm/agronom tashxisi yoki bitta mos kartochka), aks holda None:
    ikki kartochka mos kelsa — noto'g'ri kasallik dozasini bermaslik uchun dozalar ko'rsatilmaydi.
    """
    products = PRODUCTS_NOW if asks_treatment(question) else PRODUCTS_LATER
    if card is None:
        return [], (products, DOSES_UNKNOWN)
    doses = pick_doses(card, question) if asks_doses(question) else []
    return doses, (products, doses_shown(doses) if doses else DOSES_LATER)


def clean_caption(content: str | None) -> str | None:
    """Rasm izohi ixtiyoriy: bo'sh bo'lsa None, uzun bo'lsa — xato."""
    content = (content or "").strip()
    if len(content) > CONTENT_MAX:
        raise AppError(422, "message_too_long", f"Xabar {CONTENT_MAX} belgidan oshmasin.")
    return content or None


def title_from(question: str) -> str:
    """Birinchi savoldan suhbat nomi: 60 belgigacha, so'z o'rtasida kesmasdan."""
    text = re.sub(r"\s+", " ", question).strip()
    if len(text) <= TITLE_FROM_QUESTION:
        return text
    cut = text[:TITLE_FROM_QUESTION].rsplit(" ", 1)[0] or text[:TITLE_FROM_QUESTION]
    return cut.rstrip(".,;:!?") + "…"


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


class MessageService:
    def __init__(self, llm: FallbackLLM, session_factory: async_sessionmaker[AsyncSession], max_tokens: int,
                 search: CardSearch | None = None, knowledge: KnowledgeBase | None = None,
                 daily_limit: int | None = None):
        self.llm = llm
        self.daily_limit = daily_limit              # None — limitsiz (testlar va ichki skriptlar uchun)
        self.search = search
        self.knowledge = knowledge or KnowledgeBase({})
        self.session_factory = session_factory
        self.max_tokens = max_tokens

    async def _open(self, repo: ConversationRepository, user: User, conversation_id: uuid.UUID) -> Conversation:
        """Oqimdan OLDINGI tekshiruvlar: suhbat egasi (aks holda 404) va LLM sozlanganmi (aks holda 503)."""
        conv = await repo.get_owned(conversation_id, user.id)
        if conv is None:
            raise not_found()
        if not self.llm.providers:
            raise AppError(503, "llm_not_configured", "AI chat hozircha sozlanmagan.")
        await self.check_limit(repo, user)          # rasm bo'lsa — model ishlashidan OLDIN
        return conv

    async def usage(self, repo: ConversationRepository, user: User, now: datetime | None = None) -> Usage:
        now = now or datetime.now(timezone.utc)
        start, end = day_bounds(now)
        used = await repo.count_answers(user.id, start, end)
        return Usage(limit=self.daily_limit or 0, used=used, resets_at=end)

    async def check_limit(self, repo: ConversationRepository, user: User) -> None:
        if self.daily_limit is None:
            return
        now = datetime.now(timezone.utc)
        usage = await self.usage(repo, user, now)
        if usage.exhausted:
            log.info("kunlik limit tugadi: user=%s used=%d", user.id, usage.used)
            raise AppError(429, "daily_limit", limit_message(usage.limit), retry_after=usage.retry_after(now))

    async def start(self, repo: ConversationRepository, user: User, conversation_id: uuid.UUID,
                    content: str) -> AsyncIterator[str]:
        """
        Matnli savol. Xato bo'lsa (suhbat yo'q, matn bo'sh, LLM sozlanmagan) — oqim boshlanmaydi,
        oddiy JSON javob qaytadi. Keyin savol va bo'sh javob xabari saqlanadi.
        """
        question = clean_content(content)
        conv = await self._open(repo, user, conversation_id)
        history = await repo.messages(conv.id, limit=50, before=None)

        # Suhbatda avval rasm yuborilgan bo'lsa — o'sha tashxis kartochkasi birinchi o'rinda
        # ("Qanday davolayman?" savolida kasallik nomi yo'q, lekin gap o'sha rasm haqida)
        finding = await self._last_finding(repo, history)
        cards = self.find_cards(question, history)
        if finding and finding.card:
            cards = [finding.card, *[c for c in cards if c.id != finding.card.id]][:2]
        note = diagnosis_block(finding, fresh=False) if finding else None
        main = finding.card if finding and finding.card else (cards[0] if len(cards) == 1 else None)
        doses, guidance = plan_answer(main, question)
        # Agronom yangi kasallik yozgan va kartochka topilmagan — "kartochka yo'q, preparat aytma" o'rniga
        # agronom ma'lumoti asosiy manba bo'ladi
        knowledge = AGRONOMIST_KNOWLEDGE if finding and finding.new_disease else None

        user_msg, answer = await self._save_question(repo, conv, history, question)
        log.info("RAG: %s", [c.id for c in cards] or "kartochka topilmadi")
        return self._stream(user_msg.id, answer.id,
                            build_messages(history, question, cards, note, knowledge, guidance),
                            self._sources(cards), doses=doses)

    async def start_with_image(self, repo: ConversationRepository, user: User, conversation_id: uuid.UUID,
                               content: str | None, images: list[UploadedImage],
                               diagnoses: DiagnosisService) -> AsyncIterator[str]:
        """
        Rasm (+ ixtiyoriy izoh):
            1. tekshiruvlar (suhbat, LLM) — model ishlashidan OLDIN: begona suhbatga rasm saqlanmasin
            2. sifat + model (thread'da). Sifatsiz bo'lsa — ImageQualityError (endpoint 422 qaytaradi)
            3. tashxis bazaga saqlanadi (ishonchsiz bo'lsa — bot uni agronomga o'zi yuboradi)
            4. savol xabari diagnosis_id bilan, LLM'ga — model natijasi + kartochka
        """
        caption = clean_caption(content)
        conv = await self._open(repo, user, conversation_id)

        analysis = await run_in_threadpool(diagnoses.analyze, images)
        diagnosis = await diagnoses.save(DiagnosisRepository(repo.session), analysis, images)
        finding = finding_for(diagnosis, self.knowledge)
        log.info("chat rasm: %s %s p=%.3f", finding.status.value, finding.disease_id, finding.confidence)

        history = await repo.messages(conv.id, limit=50, before=None)
        title = caption or (f"Rasm: {finding.name}" if finding.name else "Rasm tahlili")
        user_msg, answer = await self._save_question(repo, conv, history, caption or PHOTO_PLACEHOLDER,
                                                     diagnosis_id=diagnosis.id, title=title)

        cards = [finding.card] if finding.card else []
        # Rasmning o'zi — "nima bo'ldi?" degani: dori va dozalar faqat izohda so'ralgan bo'lsa
        main = finding.card if finding.card and not finding.healthy else None
        doses, guidance = plan_answer(main, caption or "")
        llm_messages = build_messages(history, photo_question(caption), cards,
                                      diagnosis_block(finding, fresh=True), guidance=guidance)
        return self._stream(user_msg.id, answer.id, llm_messages, self._sources(cards),
                            start_extra={"diagnosis": finding.public()}, doses=doses)

    async def _save_question(self, repo: ConversationRepository, conv: Conversation, history: list[Message],
                             content: str, diagnosis_id: uuid.UUID | None = None,
                             title: str | None = None) -> tuple[Message, Message]:
        """Savol (complete) + bo'sh javob (streaming) bitta tranzaksiyada. Birinchi xabardan — suhbat nomi."""
        now = datetime.now(timezone.utc)
        user_msg = Message(conversation_id=conv.id, role=MessageRole.USER.value, content=content,
                           status=MessageStatus.COMPLETE.value, diagnosis_id=diagnosis_id, created_at=now)
        answer = Message(id=uuid.uuid4(), conversation_id=conv.id, role=MessageRole.ASSISTANT.value, content="",
                         status=MessageStatus.STREAMING.value, created_at=now + _TICK)
        repo.session.add_all([user_msg, answer])
        conv.updated_at = now
        if conv.title == DEFAULT_TITLE and not history:
            conv.title = title_from(title or content)    # birinchi xabardan avtomatik nom
        await repo.commit()
        return user_msg, answer

    async def _last_finding(self, repo: ConversationRepository, history: list[Message]) -> Finding | None:
        """Suhbatdagi ENG OXIRGI rasm tashxisi (holati yangilangan bo'lishi mumkin: agronom javob bergan)."""
        diagnosis_id = next((m.diagnosis_id for m in reversed(history) if m.diagnosis_id), None)
        if diagnosis_id is None:
            return None
        diagnosis = await repo.session.get(Diagnosis, diagnosis_id)
        return finding_for(diagnosis, self.knowledge) if diagnosis else None

    @staticmethod
    def _sources(cards: list[DiseaseCard]) -> list[dict]:
        return [{"id": c.id, "name": c.name_uz} for c in cards]

    def find_cards(self, question: str, history: list[Message]) -> list:
        """
        Avval faqat savolning o'zi bo'yicha. Topilmasa — oldingi savollar bilan birga:
            "Barglarda qora dog'lar"  →  ...  →  "Unga qaysi dori sepay?"  (bu savolda kasallik nomi yo'q)
        Ikkinchi savolni birinchisi bilan birga qidirsak — kartochka topiladi.
        """
        if self.search is None:
            return []
        hits = self.search.search(question)
        if not hits:
            previous = [m.content for m in history
                        if m.role == MessageRole.USER.value and m.content != PHOTO_PLACEHOLDER][-2:]
            if previous:
                hits = self.search.search(" ".join([*previous, question]))
        return [h.card for h in hits]

    async def _stream(self, user_message_id: uuid.UUID, answer_id: uuid.UUID, llm_messages,
                      sources: list[dict] | None = None, start_extra: dict | None = None,
                      doses: list[Dose] | None = None) -> AsyncIterator[str]:
        """
        doses — rasmiy dozalar: matnga qo'shilmaydi, xabarga ALOHIDA saqlanadi (frontend kartochka qilib chizadi).
        Saqlangani — mijozga aynan nima ko'rsatilganining izi (yorliq keyin o'zgarsa ham).
        """
        shown = [d.model_dump(exclude_none=True) for d in doses or []]
        yield sse("start", {"user_message_id": str(user_message_id), "assistant_message_id": str(answer_id),
                            **(start_extra or {})})
        parts: list[str] = []
        t0 = time.perf_counter()
        finished = False
        try:
            async for event in self.llm.stream(llm_messages, self.max_tokens):
                if isinstance(event, TextDelta):
                    parts.append(event.text)
                    yield sse("delta", {"text": event.text})
                elif isinstance(event, StreamEnd):
                    latency = int((time.perf_counter() - t0) * 1000)
                    await self._save(answer_id, "".join(parts), MessageStatus.COMPLETE, provider=event.provider,
                                     model=event.model, input_tokens=event.usage.input_tokens,
                                     output_tokens=event.usage.output_tokens, latency_ms=latency,
                                     doses=shown or None)
                    finished = True
                    log.info("chat javob: %s/%s %d ms, tokenlar %s→%s", event.provider, event.model, latency,
                             event.usage.input_tokens, event.usage.output_tokens)
                    yield sse("done", {"message_id": str(answer_id), "provider": event.provider,
                                       "model": event.model, "input_tokens": event.usage.input_tokens,
                                       "output_tokens": event.usage.output_tokens, "latency_ms": latency,
                                       "sources": sources or [], "doses": shown})
        except LLMError as e:
            log.warning("chat LLM xatosi: %s", e)
            await self._save(answer_id, "".join(parts), MessageStatus.FAILED, error_code=e.code,
                             provider=e.provider or None)
            finished = True
            yield sse("error", {"code": e.code, "message": ERROR_MESSAGES.get(e.code, DEFAULT_ERROR)})
        finally:
            if not finished:
                # Mijoz chiqib ketdi (yoki kutilmagan xato) — yarim javob "failed" bo'lib saqlansin.
                # shield: so'rov bekor qilinayotgan bo'lsa ham saqlash oxirigacha bajariladi.
                await asyncio.shield(self._save(answer_id, "".join(parts), MessageStatus.FAILED,
                                                error_code=CLIENT_DISCONNECTED))

    async def _save(self, answer_id: uuid.UUID, content: str, status: MessageStatus, **fields) -> None:
        async with self.session_factory() as session:
            msg = await session.get(Message, answer_id)
            if msg is None:                              # suhbat shu payt o'chirilgan bo'lishi mumkin
                return
            msg.content, msg.status = content, status.value
            for key, value in fields.items():
                setattr(msg, key, value)
            if conv := await session.get(Conversation, msg.conversation_id):
                conv.updated_at = datetime.now(timezone.utc)
            await session.commit()
