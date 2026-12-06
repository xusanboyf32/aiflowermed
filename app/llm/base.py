"""
LLM qatlami — umumiy til. Gemini ham, Groq ham, testdagi soxta LLM ham SHU shaklda gapiradi.

Chat kodi qaysi provayder ishlayotganini bilmaydi: u faqat stream() dan hodisalar oladi —
    TextDelta("Fitoftoroz ")  TextDelta("— bu ...")  ...  StreamEnd(provider, model, tokenlar)
Shuning uchun provayderni almashtirish .env dagi bitta qator (AIFM_LLM_PROVIDER).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Literal, Protocol

Role = Literal["system", "user", "assistant"]


@dataclass(frozen=True)
class ChatMessage:
    role: Role
    content: str


@dataclass
class Usage:
    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass(frozen=True)
class TextDelta:
    """Javobning navbatdagi bo'lagi (bir necha so'z) — mijozga darhol yuboriladi."""
    text: str


@dataclass(frozen=True)
class StreamEnd:
    """Javob tugadi: kim yozdi, qancha token ketdi (xarajat va solishtirish uchun)."""
    provider: str
    model: str
    usage: Usage = field(default_factory=Usage)
    finish_reason: str | None = None        # stop / length (max token tugadi) / ...


StreamEvent = TextDelta | StreamEnd


class LLMProvider(Protocol):
    name: str
    model: str

    def stream(self, messages: list[ChatMessage], max_tokens: int) -> AsyncIterator[StreamEvent]: ...

    async def aclose(self) -> None: ...


# ───────────────────────── xatolar ─────────────────────────

class LLMError(Exception):
    """
    code — mijozga va logga: nima bo'ldi.
    fallback — boshqa provayderga o'tishga arziydimi (masalan, limit tugadi — ha;
               xavfsizlik filtri bloklagan — yo'q: boshqa model orqali aylanib o'tmaymiz).
    """
    code = "llm_error"
    fallback = True

    def __init__(self, message: str, provider: str = "", retry_after: int | None = None):
        self.provider = provider
        self.retry_after = retry_after
        super().__init__(f"[{provider}] {message}" if provider else message)


class LLMRateLimited(LLMError):
    code = "rate_limited"           # 429: tekin limit tugadi


class LLMUnavailable(LLMError):
    code = "unavailable"            # 5xx, timeout, internet yo'q


class LLMOverloaded(LLMUnavailable):
    """5xx: server band yoki vaqtincha ishlamayapti. Odatda tez o'tadi — bir marta QAYTA urinishga arziydi."""
    code = "overloaded"


class LLMAuthError(LLMError):
    code = "auth"                   # 401/403: kalit noto'g'ri yoki bekor qilingan


class LLMBadRequest(LLMError):
    code = "bad_request"            # 400/404: masalan, model nomi xato


class LLMBlocked(LLMError):
    code = "blocked"                # provayderning xavfsizlik filtri javobni to'xtatdi
    fallback = False


class LLMInterrupted(LLMError):
    """Javob YARMIDA uzildi — boshqa provayderga o'tib bo'lmaydi (mijoz yarim matnni ko'rib bo'ldi)."""
    code = "interrupted"
    fallback = False


class LLMNotConfigured(LLMError):
    code = "not_configured"         # .env da birorta ham kalit yo'q
    fallback = False
