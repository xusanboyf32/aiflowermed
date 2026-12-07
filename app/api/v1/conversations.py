"""
Suhbatlar (hamma endpoint login talab qiladi — Authorization: Bearer <access token>):

POST   /api/v1/conversations                    — yangi suhbat
GET    /api/v1/conversations?cursor=&limit=     — mening suhbatlarim (oxirgisi birinchi)
GET    /api/v1/conversations/{id}               — suhbat + oxirgi xabarlar
GET    /api/v1/conversations/{id}/messages      — eskiroq xabarlar (cursor bilan)
PATCH  /api/v1/conversations/{id}               — nomini o'zgartirish
DELETE /api/v1/conversations/{id}               — bazadan butunlay o'chirish
POST   /api/v1/conversations/{id}/messages      — savol yuborish → AI javobi so'zma-so'z (SSE)
GET    /api/v1/conversations/usage          — bugungi savollar limiti (frontend: "Bugun: 12/30")
POST   /api/v1/conversations/{id}/messages/image — barg rasmi (+ izoh) → model tashxisi → AI tushuntiradi (SSE)
"""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.api.deps import get_conversation_repo, get_current_user
from app.api.uploads import quality_error, read_images
from app.chat.messaging import CONTENT_MAX, MessageService
from app.chat.schemas import (
    ConversationCreate,
    ConversationDetail,
    ConversationOut,
    ConversationRename,
    ConversationsPage,
    MessageCreate,
    MessagesPage,
)
from app.chat.service import ChatService
from app.core.config import Settings, get_settings
from app.db.models import User
from app.services.diagnosis_service import ImageQualityError
from app.domain.schemas import ErrorResponse
from app.repositories.conversation_repo import ConversationRepository

router = APIRouter(prefix="/conversations", tags=["chat"],
                   responses={401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}})
service = ChatService()

CursorParam = Query(None, description="Oldingi javobdagi next_cursor. Birinchi sahifa uchun bo'sh")


@router.post("", response_model=ConversationOut, status_code=201, summary="Yangi suhbat")
async def create(body: ConversationCreate, user: User = Depends(get_current_user),
                 repo: ConversationRepository = Depends(get_conversation_repo)):
    return ConversationOut.model_validate(await service.create(repo, user, body.title))


@router.get("", response_model=ConversationsPage, summary="Mening suhbatlarim")
async def list_conversations(cursor: str | None = CursorParam, limit: int = Query(20, ge=1, le=50),
                             user: User = Depends(get_current_user),
                             repo: ConversationRepository = Depends(get_conversation_repo)):
    return await service.list(repo, user, limit, cursor)


class UsageOut(BaseModel):
    limit: int
    used: int
    remaining: int
    resets_at: datetime


# /{conversation_id} dan OLDIN e'lon qilinadi: aks holda "usage" so'zi suhbat id'si deb o'qiladi (422)
@router.get("/usage", response_model=UsageOut, summary="Bugungi savollar limiti")
async def usage(request: Request, user: User = Depends(get_current_user),
                repo: ConversationRepository = Depends(get_conversation_repo)):
    u = await message_service(request).usage(repo, user)
    return UsageOut(limit=u.limit, used=u.used, remaining=u.remaining, resets_at=u.resets_at)


@router.get("/{conversation_id}", response_model=ConversationDetail, summary="Suhbat va oxirgi xabarlar")
async def get_conversation(conversation_id: uuid.UUID, limit: int = Query(30, ge=1, le=100),
                           user: User = Depends(get_current_user),
                           repo: ConversationRepository = Depends(get_conversation_repo)):
    return await service.detail(repo, user, conversation_id, limit)


@router.get("/{conversation_id}/messages", response_model=MessagesPage, summary="Eskiroq xabarlar")
async def get_messages(conversation_id: uuid.UUID, cursor: str | None = CursorParam,
                       limit: int = Query(30, ge=1, le=100), user: User = Depends(get_current_user),
                       repo: ConversationRepository = Depends(get_conversation_repo)):
    conv = await service.get(repo, user, conversation_id)
    return await service.messages(repo, conv, limit, cursor)


@router.patch("/{conversation_id}", response_model=ConversationOut, summary="Nomini o'zgartirish")
async def rename(conversation_id: uuid.UUID, body: ConversationRename, user: User = Depends(get_current_user),
                 repo: ConversationRepository = Depends(get_conversation_repo)):
    return ConversationOut.model_validate(await service.rename(repo, user, conversation_id, body.title))


@router.delete("/{conversation_id}", status_code=204, summary="O'chirish (butunlay)")
async def delete(conversation_id: uuid.UUID, user: User = Depends(get_current_user),
                 repo: ConversationRepository = Depends(get_conversation_repo)):
    await service.delete(repo, user, conversation_id)
    return Response(status_code=204)


def message_service(request: Request) -> MessageService:
    state = request.app.state
    return MessageService(state.llm, state.session_factory, state.llm_max_tokens, state.card_search,
                          state.diagnosis_service.knowledge, state.chat_daily_limit)


def sse_response(stream) -> StreamingResponse:
    return StreamingResponse(stream, media_type="text/event-stream", headers={
        "Cache-Control": "no-cache",
        "X-Accel-Buffering": "no",       # nginx oqimni to'plab turmasin — so'zlar darhol ketsin
    })


@router.post(
    "/{conversation_id}/messages",
    summary="Savol yuborish (javob so'zma-so'z keladi)",
    response_class=StreamingResponse,
    responses={
        200: {"description": "SSE oqimi: start → delta (ko'p marta) → done yoki error",
              "content": {"text/event-stream": {}}},
        422: {"model": ErrorResponse}, 429: {"model": ErrorResponse}, 503: {"model": ErrorResponse},
    },
)
async def send_message(conversation_id: uuid.UUID, body: MessageCreate, request: Request,
                       user: User = Depends(get_current_user),
                       repo: ConversationRepository = Depends(get_conversation_repo)):
    stream = await message_service(request).start(repo, user, conversation_id, body.content)
    return sse_response(stream)


@router.post(
    "/{conversation_id}/messages/image",
    summary="Barg rasmini yuborish (tashxis + AI izohi so'zma-so'z)",
    response_class=StreamingResponse,
    responses={
        200: {"description": "SSE oqimi: start (ichida diagnosis) → delta → done yoki error",
              "content": {"text/event-stream": {}}},
        413: {"model": ErrorResponse}, 422: {"model": ErrorResponse}, 429: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)
async def send_image(conversation_id: uuid.UUID, request: Request,
                     files: list[UploadFile] = File(..., description="1–5 ta barg rasmi (JPG/PNG)"),
                     content: str | None = Form(None, max_length=CONTENT_MAX,
                                                description="Ixtiyoriy izoh yoki savol"),
                     user: User = Depends(get_current_user),
                     repo: ConversationRepository = Depends(get_conversation_repo),
                     settings: Settings = Depends(get_settings)):
    images = await read_images(files, settings)
    try:
        stream = await message_service(request).start_with_image(
            repo, user, conversation_id, content, images, request.app.state.diagnosis_service)
    except ImageQualityError as e:
        return quality_error(e)          # qaysi rasm, nima muammo — /diagnoses bilan bir xil shaklda
    return sse_response(stream)
