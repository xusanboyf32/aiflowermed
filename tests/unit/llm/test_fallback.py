"""Zaxira provayderga o'tish (Gemini ishlamasa — Groq) va sozlamalardan yig'ish."""

import pytest

from app.core.config import Settings
from app.llm.base import (
    ChatMessage,
    LLMBlocked,
    LLMInterrupted,
    LLMNotConfigured,
    LLMOverloaded,
    LLMRateLimited,
    LLMUnavailable,
    StreamEnd,
    TextDelta,
)
from app.llm.factory import build_llm
from app.llm.fake import FakeLLM
from app.llm.fallback import FallbackLLM

pytestmark = pytest.mark.anyio
Q = [ChatMessage("user", "Salom")]


async def run(llm):
    events = [e async for e in llm.stream(Q, 100)]
    return "".join(e.text for e in events if isinstance(e, TextDelta)), events[-1]


async def test_first_provider_answers():
    first, second = FakeLLM("Birinchi javob", "gemini"), FakeLLM("Ikkinchi", "groq")
    text, end = await run(FallbackLLM([first, second]))
    assert (text, end.provider) == ("Birinchi javob", "gemini")
    assert second.calls == []                                        # zaxiraga murojaat qilinmadi


@pytest.mark.parametrize("error", [LLMRateLimited("limit"), LLMUnavailable("timeout"), LLMOverloaded("503")])
async def test_falls_back_before_any_text(error):
    llm = FallbackLLM([FakeLLM("x", "gemini", fail=error), FakeLLM("Groq javobi", "groq")], retry_delay=0)
    text, end = await run(llm)
    assert (text, end.provider) == ("Groq javobi", "groq")


async def test_overloaded_is_retried_once_on_same_provider():
    """Sinovdagi holat: Gemini 503 "high demand". Bir marta qayta urinish — ko'pincha yetarli."""
    gemini = FakeLLM("Gemini javobi", "gemini", fail=LLMOverloaded("503"), fail_times=1)
    groq = FakeLLM("Groq", "groq")
    text, end = await run(FallbackLLM([gemini, groq], retry_delay=0))
    assert (text, end.provider) == ("Gemini javobi", "gemini")
    assert len(gemini.calls) == 2 and groq.calls == []


async def test_rate_limit_is_not_retried():
    """429 (tekin limit tugadi) — qayta so'rash befoyda, darhol zaxiraga."""
    gemini = FakeLLM("x", "gemini", fail=LLMRateLimited("429"))
    await run(FallbackLLM([gemini, FakeLLM("Groq", "groq")], retry_delay=0))
    assert len(gemini.calls) == 1


async def test_overloaded_twice_goes_to_fallback():
    gemini = FakeLLM("x", "gemini", fail=LLMOverloaded("503"))
    text, end = await run(FallbackLLM([gemini, FakeLLM("Groq javobi", "groq")], retry_delay=0))
    assert end.provider == "groq" and len(gemini.calls) == 2


async def test_no_fallback_after_partial_answer():
    """Mijoz "Bu kasallik" ni ko'rib bo'ldi — Groq boshqa gap boshlasa, matn aralashib ketardi."""
    first = FakeLLM("Bu kasallik fitoftoroz", "gemini", fail=LLMInterrupted("uzildi"), fail_after_chunks=2)
    second = FakeLLM("Groq", "groq")
    with pytest.raises(LLMInterrupted):
        await run(FallbackLLM([first, second]))
    assert second.calls == []


async def test_blocked_is_not_bypassed_by_other_provider():
    """Xavfsizlik filtri bloklagan savolni boshqa model orqali "aylanib o'tmaymiz"."""
    second = FakeLLM("Groq", "groq")
    with pytest.raises(LLMBlocked):
        await run(FallbackLLM([FakeLLM("x", "gemini", fail=LLMBlocked("safety")), second]))
    assert second.calls == []


async def test_all_fail_raises_last_error():
    llm = FallbackLLM([FakeLLM("x", "gemini", fail=LLMUnavailable("timeout")),
                       FakeLLM("x", "groq", fail=LLMRateLimited("429"))])
    with pytest.raises(LLMRateLimited):
        await run(llm)


async def test_not_configured():
    with pytest.raises(LLMNotConfigured):
        await run(FallbackLLM([]))


async def test_fake_llm_reports_usage():
    _, end = await run(FakeLLM("bir ikki uch"))
    assert isinstance(end, StreamEnd) and end.usage.output_tokens is not None


# ───────────────────────── sozlamalar ─────────────────────────

def s(**kw) -> Settings:
    return Settings(_env_file=None, **kw)


def test_default_is_groq_only():
    """Kelishuv: chat uchun faqat Groq. Gemini kaliti bo'lsa ham ishlatilmaydi."""
    assert build_llm(s(gemini_api_key="g", groq_api_key="q")).names == ["groq"]
    assert build_llm(s()).names == []                                               # kalit yo'q


def test_provider_can_be_switched_from_env():
    assert build_llm(s(llm_provider="gemini", gemini_api_key="g")).names == ["gemini"]
    assert build_llm(s(llm_fallback="gemini", gemini_api_key="g", groq_api_key="q")).names == ["groq", "gemini"]
    assert build_llm(s(llm_fallback="gemini", gemini_api_key="g")).names == ["gemini"]  # Groq kalitsiz


def test_fake_provider_for_development():
    assert build_llm(s(llm_provider="fake", llm_fallback="")).names == ["fake"]
