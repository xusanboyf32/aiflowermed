"""
Bir nechta provayder: birinchisi ishlamasa — keyingisi (masalan, Gemini → Groq).

Qoida: provayder BIRORTA so'z yuborishidan OLDIN xato bersa — keyingisiga o'tamiz.
       Server band (5xx) bo'lsa — avval o'sha provayderga yana BIR marta (qisqa kutib), keyin keyingisiga.
       Limit (429) bo'lsa — qayta urinish befoyda, darhol keyingisiga.
       So'z yuborib bo'lgach uzilsa — o'tmaymiz (mijoz yarim javobni ko'rdi; ikkinchi model
       boshqacha gap boshlasa, matn aralashib ketadi) → LLMInterrupted.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator

from app.llm.base import (
    ChatMessage,
    LLMError,
    LLMNotConfigured,
    LLMOverloaded,
    LLMProvider,
    LLMUnavailable,
    StreamEvent,
)

log = logging.getLogger("llm")


class FallbackLLM:
    def __init__(self, providers: list[LLMProvider], retry_delay: float = 1.5):
        self.providers = providers
        self.retry_delay = retry_delay

    @property
    def names(self) -> list[str]:
        return [p.name for p in self.providers]

    async def stream(self, messages: list[ChatMessage], max_tokens: int) -> AsyncIterator[StreamEvent]:
        if not self.providers:
            raise LLMNotConfigured("hech bir LLM provayder sozlanmagan (.env da kalit yo'q)")
        last: LLMError | None = None
        for provider in self.providers:
            for attempt in (1, 2):
                started = False
                try:
                    async for event in provider.stream(messages, max_tokens):
                        started = True
                        yield event
                    return
                except LLMError as e:
                    if started or not e.fallback:
                        raise
                    last = e
                    if isinstance(e, LLMOverloaded) and attempt == 1:
                        log.warning("LLM %s band (%s), %.1f s dan keyin qayta urinamiz", provider.name, e.code,
                                    self.retry_delay)
                        await asyncio.sleep(self.retry_delay)
                        continue
                    log.warning("LLM %s ishlamadi (%s), keyingisiga o'tamiz: %s", provider.name, e.code, e)
                    break
        raise last or LLMUnavailable("hech bir provayder javob bermadi")

    async def aclose(self) -> None:
        for p in self.providers:
            await p.aclose()
