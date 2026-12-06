"""
Google Gemini (REST, SSE oqimi). SDK ishlatilmaydi — httpx bilan to'g'ridan-to'g'ri:
timeout va xatolarni o'zimiz boshqaramiz, testda esa HTTP'ni osongina almashtiramiz.

    POST https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent?alt=sse
    Sarlavha: x-goog-api-key (kalit URL'da EMAS — URL loglarga tushadi)

Farqlar (OpenAI uslubidan):
    - system xabar alohida maydonda: systemInstruction
    - "assistant" roli Gemini'da "model" deb ataladi
    - temperature yuborilmaydi: yangi Gemini modellarida u eskirgan (deprecated)
    - thinkingLevel: Gemini 3 javobdan oldin "o'ylaydi" va bu ham maxOutputTokens'dan joy oladi.
      Sukut (medium/high) chatda sekin va javobga token qoldirmaydi (sinovda: 800 tokendan 29 tasi
      javobga qoldi). Chat uchun "low" — tez va arzon.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

import httpx

from app.llm.base import ChatMessage, LLMBlocked, LLMInterrupted, StreamEnd, StreamEvent, TextDelta, Usage
from app.llm.http import raise_for_status, sse_data, transport_error

BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
BLOCK_REASONS = {"SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION"}


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str, model: str, timeout: float = 30.0,
                 transport: httpx.AsyncBaseTransport | None = None, thinking_level: str | None = "low"):
        self.model = model
        self.thinking_level = thinking_level
        self._client = httpx.AsyncClient(
            base_url=BASE_URL, transport=transport,
            headers={"x-goog-api-key": api_key, "content-type": "application/json"},
            # connect — ulanish; read — ikki bo'lak ORASIDAGI eng uzoq kutish (butun javob emas)
            timeout=httpx.Timeout(timeout, connect=10.0),
        )

    def build_body(self, messages: list[ChatMessage], max_tokens: int) -> dict:
        system = "\n\n".join(m.content for m in messages if m.role == "system")
        contents = [{"role": "model" if m.role == "assistant" else "user", "parts": [{"text": m.content}]}
                    for m in messages if m.role != "system"]
        config: dict = {"maxOutputTokens": max_tokens}
        if self.thinking_level:
            config["thinkingConfig"] = {"thinkingLevel": self.thinking_level}
        body: dict = {"contents": contents, "generationConfig": config}
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        return body

    async def stream(self, messages: list[ChatMessage], max_tokens: int) -> AsyncIterator[StreamEvent]:
        url = f"/models/{self.model}:streamGenerateContent"
        usage, finish, sent_text = Usage(), None, False
        try:
            async with self._client.stream("POST", url, params={"alt": "sse"},
                                           json=self.build_body(messages, max_tokens)) as response:
                await raise_for_status(response, self.name)
                async for data in sse_data(response):
                    chunk = json.loads(data)
                    if reason := chunk.get("promptFeedback", {}).get("blockReason"):
                        raise LLMBlocked(f"savol bloklandi: {reason}", self.name)
                    for cand in chunk.get("candidates", [])[:1]:
                        for part in cand.get("content", {}).get("parts", []):
                            if part.get("text") and not part.get("thought"):   # "o'ylash" qismlari mijozga emas
                                sent_text = True
                                yield TextDelta(part["text"])
                        finish = cand.get("finishReason") or finish
                    if meta := chunk.get("usageMetadata"):
                        usage = Usage(meta.get("promptTokenCount"), meta.get("candidatesTokenCount"))
        except (httpx.TimeoutException, httpx.TransportError) as e:
            err = transport_error(e, self.name)
            raise (LLMInterrupted(str(err), self.name) if sent_text else err) from e
        if finish in BLOCK_REASONS and not sent_text:
            raise LLMBlocked(f"javob bloklandi: {finish}", self.name)
        yield StreamEnd(self.name, self.model, usage, (finish or "").lower() or None)

    async def aclose(self) -> None:
        await self._client.aclose()
