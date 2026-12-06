"""
Groq (OpenAI bilan mos API, SSE oqimi).

    POST https://api.groq.com/openai/v1/chat/completions   {"stream": true, ...}
    Sarlavha: Authorization: Bearer <kalit>

Token sarfi oxirgi bo'lakda keladi (stream_options.include_usage): "usage" yoki "x_groq.usage" ichida.
reasoning_effort: gpt-oss "o'ylovchi" model — o'ylash ham token limitidan joy oladi
(sinovda javoblar gap o'rtasida uzildi). Chat uchun "low".
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

import httpx

from app.llm.base import ChatMessage, LLMInterrupted, StreamEnd, StreamEvent, TextDelta, Usage
from app.llm.http import raise_for_status, sse_data, transport_error

BASE_URL = "https://api.groq.com/openai/v1"


class GroqProvider:
    name = "groq"

    def __init__(self, api_key: str, model: str, timeout: float = 30.0,
                 transport: httpx.AsyncBaseTransport | None = None, reasoning_effort: str | None = "low"):
        self.model = model
        self.reasoning_effort = reasoning_effort
        self._client = httpx.AsyncClient(
            base_url=BASE_URL, transport=transport,
            headers={"authorization": f"Bearer {api_key}", "content-type": "application/json"},
            timeout=httpx.Timeout(timeout, connect=10.0),
        )

    def build_body(self, messages: list[ChatMessage], max_tokens: int) -> dict:
        body = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": True,
            "stream_options": {"include_usage": True},
            "max_completion_tokens": max_tokens,
            "temperature": 0.3,             # agronomik maslahat — ijodkorlik emas, barqarorlik kerak
        }
        if self.reasoning_effort:
            body["reasoning_effort"] = self.reasoning_effort
        return body

    async def stream(self, messages: list[ChatMessage], max_tokens: int) -> AsyncIterator[StreamEvent]:
        usage, finish, sent_text = Usage(), None, False
        try:
            async with self._client.stream("POST", "/chat/completions",
                                           json=self.build_body(messages, max_tokens)) as response:
                await raise_for_status(response, self.name)
                async for data in sse_data(response):
                    if data == "[DONE]":
                        break
                    chunk = json.loads(data)
                    for choice in chunk.get("choices", [])[:1]:
                        if text := (choice.get("delta") or {}).get("content"):
                            sent_text = True
                            yield TextDelta(text)
                        finish = choice.get("finish_reason") or finish
                    raw = chunk.get("usage") or (chunk.get("x_groq") or {}).get("usage")
                    if raw:
                        usage = Usage(raw.get("prompt_tokens"), raw.get("completion_tokens"))
        except (httpx.TimeoutException, httpx.TransportError) as e:
            err = transport_error(e, self.name)
            raise (LLMInterrupted(str(err), self.name) if sent_text else err) from e
        yield StreamEnd(self.name, self.model, usage, finish)

    async def aclose(self) -> None:
        await self._client.aclose()
