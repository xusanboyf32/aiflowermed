"""Sozlamalardan (.env) LLM yig'ish: asosiy provayder + zaxira."""

from __future__ import annotations

import logging

from app.core.config import Settings
from app.llm.base import LLMProvider
from app.llm.fake import FakeLLM
from app.llm.fallback import FallbackLLM
from app.llm.gemini import GeminiProvider
from app.llm.groq import GroqProvider

log = logging.getLogger("llm")


def make_provider(name: str, settings: Settings) -> LLMProvider | None:
    """Kaliti bo'lmagan provayder — None (xato emas: masalan, faqat Groq ishlatilishi mumkin)."""
    if name == "gemini" and settings.gemini_api_key:
        return GeminiProvider(settings.gemini_api_key, settings.gemini_model, settings.llm_timeout_seconds,
                              thinking_level=settings.gemini_thinking_level or None)
    if name == "groq" and settings.groq_api_key:
        return GroqProvider(settings.groq_api_key, settings.groq_model, settings.llm_timeout_seconds,
                            reasoning_effort=settings.groq_reasoning_effort or None)
    if name == "fake":
        return FakeLLM("Salom! Bu sinov rejimi: haqiqiy LLM ulanmagan (AIFM_LLM_PROVIDER=fake).")
    return None


def build_llm(settings: Settings) -> FallbackLLM:
    order = [settings.llm_provider, *(x.strip() for x in settings.llm_fallback.split(",") if x.strip())]
    providers, seen = [], set()
    for name in order:
        if name in seen:
            continue
        seen.add(name)
        if p := make_provider(name, settings):
            providers.append(p)
        else:
            log.warning("LLM '%s' o'tkazib yuborildi: .env da kaliti yo'q yoki nomi noma'lum", name)
    if not providers:
        log.warning("Birorta LLM sozlanmagan — chat javob bera olmaydi (tashxis ishlayveradi)")
    return FallbackLLM(providers)
