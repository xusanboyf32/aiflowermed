"""
Soxta LLM — testlar va kalitsiz ishlab chiqish uchun (AIFM_LLM_PROVIDER=fake).
Haqiqiy internetga chiqmaydi, pul sarflamaydi, har safar bir xil javob beradi.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from app.llm.base import ChatMessage, LLMError, StreamEnd, StreamEvent, TextDelta, Usage


class FakeLLM:
    def __init__(self, reply: str = "Bu soxta LLM javobi.", name: str = "fake",
                 fail: LLMError | None = None, fail_after_chunks: int | None = None,
                 fail_times: int | None = None):
        self.name, self.model = name, f"{name}-model"
        self.reply, self.fail, self.fail_after_chunks = reply, fail, fail_after_chunks
        self.fail_times = fail_times                      # None — har safar; 1 — faqat birinchi chaqiruvda
        self.calls: list[list[ChatMessage]] = []          # testda: LLM'ga nima yuborilganini tekshirish

    async def stream(self, messages: list[ChatMessage], max_tokens: int) -> AsyncIterator[StreamEvent]:
        self.calls.append(list(messages))
        failing = self.fail and (self.fail_times is None or len(self.calls) <= self.fail_times)
        if failing and self.fail_after_chunks is None:
            raise self.fail
        for i, word in enumerate(self.reply.split(" ")):
            if failing and self.fail_after_chunks == i:
                raise self.fail
            yield TextDelta(word if i == 0 else " " + word)
        yield StreamEnd(self.name, self.model,
                        Usage(sum(len(m.content) // 4 for m in messages), len(self.reply) // 4), "stop")

    async def aclose(self) -> None:
        pass
