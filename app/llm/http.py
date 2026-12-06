"""HTTP yordamchilar: SSE (Server-Sent Events) qatorlarini o'qish va HTTP xatolarini LLMError'ga aylantirish."""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx

from app.llm.base import LLMAuthError, LLMBadRequest, LLMError, LLMOverloaded, LLMRateLimited, LLMUnavailable


async def sse_data(response: httpx.Response) -> AsyncIterator[str]:
    """
    SSE oqimi:   data: {...}\\n\\n   data: {...}\\n\\n   data: [DONE]
    Faqat "data:" qatorlarining ichini qaytaradi (bo'sh qatorlar, izohlar, event: — tashlanadi).
    """
    async for line in response.aiter_lines():
        if line.startswith("data:"):
            yield line[5:].strip()


async def raise_for_status(response: httpx.Response, provider: str) -> None:
    """Xato holatida javob tanasini o'qib (sababi uchun), mos LLMError tashlaydi."""
    if response.status_code < 400:
        return
    body = (await response.aread()).decode(errors="replace")[:300]
    status = response.status_code
    if status == 429:
        retry = response.headers.get("retry-after")
        raise LLMRateLimited(f"limit tugadi: {body}", provider,
                             retry_after=int(float(retry)) if retry and retry.replace(".", "").isdigit() else None)
    if status in (401, 403):
        raise LLMAuthError(f"kalit qabul qilinmadi ({status})", provider)    # tanasida kalit bo'lishi mumkin — yozmaymiz
    if status in (400, 404, 422):
        raise LLMBadRequest(f"{status}: {body}", provider)
    if status >= 500:
        raise LLMOverloaded(f"{status}: {body}", provider)
    raise LLMError(f"{status}: {body}", provider)


def transport_error(e: Exception, provider: str) -> LLMError:
    if isinstance(e, httpx.TimeoutException):
        return LLMUnavailable("javob kutish vaqti tugadi (timeout)", provider)
    return LLMUnavailable(f"ulanib bo'lmadi: {type(e).__name__}", provider)
