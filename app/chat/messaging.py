"""
Savol yuborish → LLM javobi so'zma-so'z (SSE oqimi).

Oqim (har bir hodisa — "event: <nomi>\\ndata: <json>\\n\\n"):
    start  {"user_message_id", "assistant_message_id"}
    delta  {"text": "Fitoftoroz "}            ← ko'p marta
    done   {"message_id", "provider", "model", "input_tokens", "output_tokens", "latency_ms",
            "sources": [{"id", "name"}]}     ← javob qaysi kartochkalarga tayangan (RAG)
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

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.chat.prompt import build_messages
from app.chat.service import DEFAULT_TITLE, not_found
from app.core.errors import AppError
from app.db.models import Conversation, Message, MessageRole, MessageStatus, User
from app.knowledge.search import CardSearch
from app.llm.base import LLMError, StreamEnd, TextDelta
from app.llm.fallback import FallbackLLM
from app.repositories.conversation_repo import ConversationRepository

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
                 search: CardSearch | None = None):
        self.llm = llm
        self.search = search
        self.session_factory = session_factory
        self.max_tokens = max_tokens

    async def start(self, repo: ConversationRepository, user: User, conversation_id: uuid.UUID,
                    content: str) -> AsyncIterator[str]:
        """
        Oqim BOSHLANISHIDAN OLDIN tekshiriladigan hamma narsa shu yerda (xato bo'lsa — oddiy JSON javob):
        suhbat egasi, matn, LLM sozlanganmi. Keyin savol va bo'sh javob xabari saqlanadi.
        """
        question = clean_content(content)
        conv = await repo.get_owned(conversation_id, user.id)
        if conv is None:
            raise not_found()
        if not self.llm.providers:
            raise AppError(503, "llm_not_configured", "AI chat hozircha sozlanmagan.")

        history = await repo.messages(conv.id, limit=50, before=None)
        now = datetime.now(timezone.utc)
        user_msg = Message(conversation_id=conv.id, role=MessageRole.USER.value, content=question,
                           status=MessageStatus.COMPLETE.value, created_at=now)
        answer = Message(id=uuid.uuid4(), conversation_id=conv.id, role=MessageRole.ASSISTANT.value, content="",
                         status=MessageStatus.STREAMING.value, created_at=now + _TICK)
        repo.session.add_all([user_msg, answer])
        conv.updated_at = now
        if conv.title == DEFAULT_TITLE and not history:
            conv.title = title_from(question)            # birinchi savoldan avtomatik nom
        await repo.commit()

        cards = self.find_cards(question, history)
        log.info("RAG: %s", [c.id for c in cards] or "kartochka topilmadi")
        llm_messages = build_messages(history, question, cards)
        sources = [{"id": c.id, "name": c.name_uz} for c in cards]
        return self._stream(user_msg.id, answer.id, llm_messages, sources)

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
            previous = [m.content for m in history if m.role == MessageRole.USER.value][-2:]
            if previous:
                hits = self.search.search(" ".join([*previous, question]))
        return [h.card for h in hits]

    async def _stream(self, user_message_id: uuid.UUID, answer_id: uuid.UUID, llm_messages,
                      sources: list[dict] | None = None) -> AsyncIterator[str]:
        yield sse("start", {"user_message_id": str(user_message_id), "assistant_message_id": str(answer_id)})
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
                                     output_tokens=event.usage.output_tokens, latency_ms=latency)
                    finished = True
                    log.info("chat javob: %s/%s %d ms, tokenlar %s→%s", event.provider, event.model, latency,
                             event.usage.input_tokens, event.usage.output_tokens)
                    yield sse("done", {"message_id": str(answer_id), "provider": event.provider,
                                       "model": event.model, "input_tokens": event.usage.input_tokens,
                                       "output_tokens": event.usage.output_tokens, "latency_ms": latency,
                                       "sources": sources or []})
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
                                                error_code="client_disconnected"))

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
