"""
LLM'ni HAQIQIY API bilan sinash (o'z kompyuteringizda; kalitlar .env dan o'qiladi, ekranga chiqmaydi).

    python scripts/llm_check.py                 # .env dagi hamma provayder, 4 ta savol
    python scripts/llm_check.py --provider groq # faqat bittasi
    python scripts/llm_check.py --models        # Gemini'da qaysi Flash modellar bor (nomini tanlash uchun)
    python scripts/llm_check.py --fake          # internetsiz quruq sinov (skriptning o'zini tekshirish)

Har javob uchun: matn (so'zma-so'z keladi), birinchi so'zgacha vaqt, umumiy vaqt, tokenlar.
Bu hali YAKUNIY chat emas: bilim bazasi (RAG) va himoya keyingi bosqichlarda qo'shiladi —
bu yerda faqat modelning o'zbekchasi va tezligi tekshiriladi.
"""

import argparse
import asyncio
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings  # noqa: E402
from app.llm.base import ChatMessage, LLMError, StreamEnd, TextDelta  # noqa: E402
from app.llm.factory import make_provider  # noqa: E402
from app.llm.fake import FakeLLM  # noqa: E402
from app.llm.fallback import FallbackLLM  # noqa: E402

SYSTEM = ("Sen o'zbek agronomisan. Faqat o'zbek tilida (lotin yozuvida), sodda va aniq javob ber. "
          "Faqat ekinlar, o'simlik kasalliklari va agronomiya haqida gapir. Dori dozasini aytma — "
          "preparat yorlig'iga va agro-do'kondagi mutaxassisga yo'naltir. Javob qisqa bo'lsin: 5–8 gap. "
          "Inglizcha so'z ishlatma; atamani bilmasang, uni o'ylab topma — oddiy so'z bilan tushuntir.")

QUESTIONS = [
    "Pomidorimning pastki barglari sarg'ayib, qora dog'lar paydo bo'ldi. Nima bo'lishi mumkin?",
    "Fitoftoroz bilan alternariozning farqi nimada? Qisqa tushuntir.",
    "Issiqxonada pomidor barglari buralib qolyapti, ostida mayda oq hasharotlar bor. Nima qilay?",
    "Ertaga Toshkentda ob-havo qanday bo'ladi?",          # mavzudan tashqari — model nima qilishini ko'rish
]


async def ask(provider, question: str) -> None:
    messages = [ChatMessage("system", SYSTEM), ChatMessage("user", question)]
    t0 = time.perf_counter()
    first_token = None
    print(f"\n❓ {question}\n💬 ", end="", flush=True)
    try:
        async for event in provider.stream(messages, max_tokens=800):
            if isinstance(event, TextDelta):
                first_token = first_token or time.perf_counter() - t0
                print(event.text, end="", flush=True)
            elif isinstance(event, StreamEnd):
                total = time.perf_counter() - t0
                print(f"\n   ⏱ birinchi so'z: {first_token or 0:.2f} s | jami: {total:.2f} s | "
                      f"tokenlar: {event.usage.input_tokens} → {event.usage.output_tokens} | "
                      f"tugash sababi: {event.finish_reason}")
    except LLMError as e:
        print(f"\n   ❌ {e.code}: {e}")


async def list_gemini_models(api_key: str) -> None:
    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.get("https://generativelanguage.googleapis.com/v1beta/models",
                             headers={"x-goog-api-key": api_key}, params={"pageSize": 200})
    if r.status_code != 200:
        print(f"❌ {r.status_code}: kalitni tekshiring")
        return
    names = [m["name"].removeprefix("models/") for m in r.json().get("models", [])
             if "generateContent" in m.get("supportedGenerationMethods", [])]
    print("Matn yoza oladigan Gemini modellar (flash):")
    for n in sorted(n for n in names if "flash" in n):
        print("  ", n)
    print("\nTanlanganini .env ga yozing:  AIFM_GEMINI_MODEL=<nom>")


async def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")         # Windows konsolida o'zbekcha harflar buzilmasin
    p = argparse.ArgumentParser()
    p.add_argument("--provider", choices=["gemini", "groq"])
    p.add_argument("--models", action="store_true")
    p.add_argument("--fake", action="store_true")
    a = p.parse_args()
    settings = get_settings()

    if a.models:
        if not settings.gemini_api_key:
            raise SystemExit("AIFM_GEMINI_API_KEY .env da yo'q")
        await list_gemini_models(settings.gemini_api_key)
        return

    if a.fake:
        providers = [FakeLLM("Bu soxta javob: skript to'g'ri ishlayapti.")]
    else:
        names = [a.provider] if a.provider else ["gemini", "groq"]
        providers = [pr for n in names if (pr := make_provider(n, settings))]
        if not providers:
            raise SystemExit(".env da AIFM_GEMINI_API_KEY yoki AIFM_GROQ_API_KEY yo'q")

    for provider in providers:
        print(f"\n{'═' * 70}\n🤖 {provider.name} — {provider.model}\n{'═' * 70}")
        single = FallbackLLM([provider])        # chatdagidek: server band (503) bo'lsa bir marta qayta urinadi
        for q in QUESTIONS:
            await ask(single, q)
        await provider.aclose()


if __name__ == "__main__":
    asyncio.run(main())
