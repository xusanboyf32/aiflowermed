# aiflowermed — AI agronomist for Uzbek farmers

Photograph a tomato leaf → the app tells you which disease it is, what to do now, which
preparations work and **at what official dose** — in Uzbek (Latin or Cyrillic). When the model
is not sure, a human agronomist answers through Telegram, and the answer lands in the same chat.

> **Core principle:** the vision model *detects*, the verified knowledge base *provides the facts*,
> the LLM only *explains*. The LLM never invents a disease, a product name or a dose.

## Features

| | |
|---|---|
| **Disease detection** | Own EfficientNet-B0 model (10 tomato classes), served with ONNX Runtime. Image-quality gate (blur, darkness, fruit instead of leaf) before inference. |
| **Human in the loop** | Confidence < 0.70 → the case goes to an agronomist's Telegram bot. Row locks (`SELECT … FOR UPDATE`) prevent two agronomists from overwriting each other. Their labels are stored for retraining. |
| **AI chat** | ChatGPT-style chat restricted to agronomy. Token streaming over SSE, conversation history, auto titles, cursor pagination. |
| **Grounding / RAG** | Trigram TF-IDF retrieval over agronomist-approved disease cards (Latin + Cyrillic queries), measured on a 21-question retrieval eval set. |
| **Photo in chat** | A photo sent in the chat is diagnosed by the model; the LLM explains the result using the matched card. Follow-up questions stay anchored to that diagnosis. |
| **Official doses** | 29 dose entries from state registries (RU Goskatalog, PL MRiRW labels) with source links. Doses are appended to answers **by code, verbatim** — the LLM never sees the numbers, so it cannot distort them. |
| **Agronomist → chat** | The agronomist's verdict is posted into the user's conversation in the same DB transaction, plus an in-app notification. |
| **LLM layer** | Provider-agnostic (Groq, Gemini), fallback provider, retry on 5xx, typed errors, partial answers saved on client disconnect. |
| **Auth** | Argon2id, JWT access (15 min) + rotating refresh token in an httpOnly cookie, reuse detection → family revoke, login throttling, password change invalidates old tokens. |
| **Guardrails** | Off-topic refusal, prompt-injection rule, daily question limit (30/user, Tashkent day), "the model does not see images" rule. |

## Architecture

```mermaid
flowchart LR
    U[User / frontend] -->|photo, question| API[FastAPI]
    API --> Q[Quality gate] --> M[ONNX model]
    M -->|confident| K[Disease cards YAML]
    M -->|not sure| B[Telegram bot] --> A[Agronomist]
    A -->|verdict| DB[(PostgreSQL)]
    K --> L[LLM: Groq / Gemini]
    L -->|SSE stream + verbatim doses| U
    API <--> DB
```

More detail (in Uzbek): [ARCHITECTURE.md](ARCHITECTURE.md).

## Tech stack

**Backend:** Python 3.11 · FastAPI · SQLAlchemy 2 (async) · PostgreSQL · Alembic · ONNX Runtime · PyTorch/timm (training) ·
aiogram 3 · httpx (SSE) · Pydantic v2 · pytest

**Frontend:** React 19 · TypeScript · Vite · Tailwind CSS 4 · TanStack Query · React Router · Vitest + Testing Library

**CI:** GitHub Actions — backend tests on a PostgreSQL service + frontend lint/typecheck/tests/build in parallel

## Run locally

```bash
python -m venv .venv && .venv\Scripts\activate        # Windows
pip install -r requirements.txt -r requirements-dev.txt
copy .env.example .env                                  # then fill in secrets
docker compose up -d                                    # PostgreSQL (or use your own)
alembic upgrade head
uvicorn app.main:app --reload --port 8001               # API docs: http://127.0.0.1:8001/docs
python -m app.bot                                       # agronomist Telegram bot (optional)

cd frontend && npm install && npm run dev               # web app: http://localhost:5173 (proxies /api → :8001)
```

## Frontend security

- Access token lives **only in memory** (never `localStorage`); the refresh token is an httpOnly cookie the JS can't read.
- Concurrent 401s trigger **one** refresh (single-flight) so refresh-token rotation never misfires as "reuse".
- Same-origin in dev and prod (Vite proxy / nginx), so the `SameSite=strict` cookie just works — no wildcard CORS.
- Post-login redirect only to in-app paths (open-redirect guard); `dangerouslySetInnerHTML` is banned by lint.
- Logout in one tab logs out every tab (`BroadcastChannel`); the query cache is wiped on logout.

## Tests

```bash
pytest -q                                               # ~640 tests, SQLite by default
set AIFM_TEST_DATABASE_URL=postgresql+asyncpg://...     # run the same suite on PostgreSQL
```

CI runs every pull request against a real PostgreSQL service, so concurrency bugs
(row locks, unique constraints) are caught before merge.

## Model

| | |
|---|---|
| Architecture | EfficientNet-B0, 224×224, exported to ONNX (SHA-256 verified at startup) |
| Test set (PlantVillage, 2181 images) | accuracy 99.9 %, macro-F1 99.9 % |
| Field photos | **not measured yet** — PlantVillage is lab imagery; field accuracy is expected to be lower. This is why low-confidence cases go to a human and their labels are kept for model v2. |

## Status

Backend: done for tomato. Frontend: auth, profile, streaming chat with photo diagnosis, doses and notifications done; PWA next. Then: deployment (Docker, CD, backups, monitoring),
field-photo evaluation and model v2, more crops.

> Medical-style disclaimer: dose information comes from foreign state registries and is shown
> with a source; users are told to follow the label of the package they actually bought.
