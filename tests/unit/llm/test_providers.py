"""
Gemini va Groq: so'rov to'g'ri tuzilganmi, oqim (SSE) to'g'ri o'qiladimi, xatolar to'g'ri tasniflanadimi.
Internetga chiqilmaydi: httpx.MockTransport — "soxta server" provayderning haqiqiy formatida javob beradi.
"""

import json

import httpx
import pytest

from app.llm.base import (
    ChatMessage,
    LLMAuthError,
    LLMBadRequest,
    LLMBlocked,
    LLMInterrupted,
    LLMOverloaded,
    LLMRateLimited,
    LLMUnavailable,
    StreamEnd,
    TextDelta,
)
from app.llm.gemini import GeminiProvider
from app.llm.groq import GroqProvider

pytestmark = pytest.mark.anyio

MESSAGES = [
    ChatMessage("system", "Sen agronomsan."),
    ChatMessage("user", "Barglarda dog' bor"),
    ChatMessage("assistant", "Qanday rangda?"),
    ChatMessage("user", "Qora"),
]


def sse(*events: dict | str) -> bytes:
    return "".join(f"data: {e if isinstance(e, str) else json.dumps(e)}\n\n" for e in events).encode()


class Server:
    """Soxta server: kelgan so'rovni eslab qoladi, tayyor javobni qaytaradi."""

    def __init__(self, status=200, body=b"", headers=None, error: Exception | None = None):
        self.status, self.body, self.headers, self.error = status, body, headers or {}, error
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.error:
            raise self.error
        return httpx.Response(self.status, content=self.body, headers=self.headers)

    @property
    def json(self) -> dict:
        return json.loads(self.requests[0].content)


async def collect(provider, messages=MESSAGES):
    events = [e async for e in provider.stream(messages, max_tokens=500)]
    await provider.aclose()
    text = "".join(e.text for e in events if isinstance(e, TextDelta))
    return text, events[-1]


def gemini(server) -> GeminiProvider:
    return GeminiProvider("gem-secret-key", "gemini-3.7-flash", transport=httpx.MockTransport(server))


def groq(server) -> GroqProvider:
    return GroqProvider("gsk-secret-key", "openai/gpt-oss-120b", transport=httpx.MockTransport(server))


# ───────────────────────── Gemini ─────────────────────────

GEMINI_OK = sse(
    {"candidates": [{"content": {"parts": [{"text": "Bu "}], "role": "model"}}]},
    {"candidates": [{"content": {"parts": [{"text": "ichki o'ylash", "thought": True}]}}]},
    {"candidates": [{"content": {"parts": [{"text": "fitoftoroz."}]}, "finishReason": "STOP"}],
     "usageMetadata": {"promptTokenCount": 42, "candidatesTokenCount": 7}},
)


async def test_gemini_stream():
    server = Server(body=GEMINI_OK)
    text, end = await collect(gemini(server))
    assert text == "Bu fitoftoroz."                                  # "thought" qismi mijozga chiqmadi
    assert isinstance(end, StreamEnd)
    assert (end.provider, end.model, end.finish_reason) == ("gemini", "gemini-3.7-flash", "stop")
    assert (end.usage.input_tokens, end.usage.output_tokens) == (42, 7)


async def test_gemini_request_format():
    server = Server(body=GEMINI_OK)
    await collect(gemini(server))
    req = server.requests[0]
    assert req.url.path == "/v1beta/models/gemini-3.7-flash:streamGenerateContent"
    assert req.url.params["alt"] == "sse"
    assert req.headers["x-goog-api-key"] == "gem-secret-key"
    assert "gem-secret-key" not in str(req.url)                       # kalit URL'da emas (loglarga tushmasin)
    body = server.json
    assert body["systemInstruction"] == {"parts": [{"text": "Sen agronomsan."}]}
    assert [c["role"] for c in body["contents"]] == ["user", "model", "user"]   # assistant → model
    assert body["generationConfig"] == {"maxOutputTokens": 500, "thinkingConfig": {"thinkingLevel": "low"}}
    assert "temperature" not in json.dumps(body)                     # yangi Gemini'da eskirgan


async def test_gemini_blocked_question():
    server = Server(body=sse({"promptFeedback": {"blockReason": "SAFETY"}}))
    with pytest.raises(LLMBlocked):
        await collect(gemini(server))


async def test_gemini_blocked_answer():
    server = Server(body=sse({"candidates": [{"finishReason": "SAFETY"}]}))
    with pytest.raises(LLMBlocked):
        await collect(gemini(server))


# ───────────────────────── Groq ─────────────────────────

GROQ_OK = sse(
    {"choices": [{"delta": {"role": "assistant", "content": ""}}]},
    {"choices": [{"delta": {"content": "Bu "}}]},
    {"choices": [{"delta": {"content": "alternarioz."}, "finish_reason": "stop"}]},
    {"choices": [], "x_groq": {"usage": {"prompt_tokens": 50, "completion_tokens": 9}}},
    "[DONE]",
)


async def test_groq_stream():
    server = Server(body=GROQ_OK)
    text, end = await collect(groq(server))
    assert text == "Bu alternarioz."
    assert (end.provider, end.finish_reason) == ("groq", "stop")
    assert (end.usage.input_tokens, end.usage.output_tokens) == (50, 9)


async def test_groq_usage_in_standard_field():
    body = sse({"choices": [{"delta": {"content": "Ha."}}]},
               {"choices": [], "usage": {"prompt_tokens": 5, "completion_tokens": 1}}, "[DONE]")
    _, end = await collect(groq(Server(body=body)))
    assert end.usage.output_tokens == 1


async def test_groq_request_format():
    server = Server(body=GROQ_OK)
    await collect(groq(server))
    req = server.requests[0]
    assert req.url.path == "/openai/v1/chat/completions"
    assert req.headers["authorization"] == "Bearer gsk-secret-key"
    body = server.json
    assert body["stream"] is True and body["stream_options"] == {"include_usage": True}
    assert [m["role"] for m in body["messages"]] == ["system", "user", "assistant", "user"]
    assert body["max_completion_tokens"] == 500
    assert body["reasoning_effort"] == "low"


async def test_thinking_settings_can_be_turned_off():
    """.env da bo'sh qoldirilsa — parametr umuman yuborilmaydi (modelning o'z sukuti)."""
    g, q = Server(body=GEMINI_OK), Server(body=GROQ_OK)
    await collect(GeminiProvider("k", "m", transport=httpx.MockTransport(g), thinking_level=None))
    await collect(GroqProvider("k", "m", transport=httpx.MockTransport(q), reasoning_effort=None))
    assert "thinkingConfig" not in g.json["generationConfig"]
    assert "reasoning_effort" not in q.json


# ───────────────────────── xatolar (ikkalasi uchun bir xil) ─────────────────────────

@pytest.mark.parametrize("make", [gemini, groq], ids=["gemini", "groq"])
@pytest.mark.parametrize("status,error", [
    (429, LLMRateLimited), (401, LLMAuthError), (403, LLMAuthError),
    (400, LLMBadRequest), (404, LLMBadRequest), (500, LLMOverloaded), (503, LLMOverloaded),
])
async def test_http_errors(make, status, error):
    with pytest.raises(error):
        await collect(make(Server(status=status, body=b'{"error": "x"}')))


@pytest.mark.parametrize("make", [gemini, groq], ids=["gemini", "groq"])
async def test_rate_limit_retry_after(make):
    with pytest.raises(LLMRateLimited) as e:
        await collect(make(Server(status=429, body=b"{}", headers={"retry-after": "17"})))
    assert e.value.retry_after == 17


@pytest.mark.parametrize("make", [gemini, groq], ids=["gemini", "groq"])
async def test_auth_error_does_not_leak_body(make):
    """401 javobida kalit qaytishi mumkin — xato matniga (va logga) tushmasligi kerak."""
    with pytest.raises(LLMAuthError) as e:
        await collect(make(Server(status=401, body=b'{"error": "bad key gem-secret-key"}')))
    assert "secret" not in str(e.value)


@pytest.mark.parametrize("make", [gemini, groq], ids=["gemini", "groq"])
@pytest.mark.parametrize("exc", [httpx.ConnectError("no route"), httpx.ReadTimeout("slow")])
async def test_network_errors(make, exc):
    with pytest.raises(LLMUnavailable):
        await collect(make(Server(error=exc)))


class BreaksMidway(httpx.AsyncByteStream):
    """Bitta bo'lak yuborib, keyin ulanish uziladi."""

    def __init__(self, first: bytes):
        self.first = first

    async def __aiter__(self):
        yield self.first
        raise httpx.ReadError("ulanish uzildi")


@pytest.mark.parametrize("make,first", [
    (gemini, sse({"candidates": [{"content": {"parts": [{"text": "Bu "}]}}]})),
    (groq, sse({"choices": [{"delta": {"content": "Bu "}}]})),
], ids=["gemini", "groq"])
async def test_break_after_text_is_interrupted(make, first):
    """Yarim javobdan keyin uzilish — LLMInterrupted (zaxira provayderga o'tib bo'lmaydi)."""
    def handler(request):
        return httpx.Response(200, stream=BreaksMidway(first))
    with pytest.raises(LLMInterrupted):
        await collect(make(handler))
