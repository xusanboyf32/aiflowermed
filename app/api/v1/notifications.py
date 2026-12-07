"""
Bildirishnomalar (login talab qiladi):

GET  /api/v1/notifications                — oxirgilari (?unread_only=true — faqat o'qilmaganlar)
GET  /api/v1/notifications/unread-count   — o'qilmaganlar soni (frontend har 20–30 soniyada so'raydi)
POST /api/v1/notifications/{id}/read      — o'qildi (ustiga bosilganda)
POST /api/v1/notifications/read-all       — hammasi o'qildi

Bosilganda frontend conversation_id va message_id bo'yicha o'sha chatdagi agronom xabariga o'tadi.
"""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict

from app.api.deps import get_current_user, get_session
from app.core.errors import AppError
from app.db.models import User
from app.domain.schemas import ErrorResponse
from app.repositories.notification_repo import NotificationRepository

router = APIRouter(prefix="/notifications", tags=["notifications"],
                   responses={401: {"model": ErrorResponse}})


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str
    text: str
    conversation_id: uuid.UUID
    message_id: uuid.UUID
    created_at: datetime
    read_at: datetime | None


class NotificationsOut(BaseModel):
    items: list[NotificationOut]
    unread_count: int


class UnreadCount(BaseModel):
    count: int


def get_notification_repo(session=Depends(get_session)) -> NotificationRepository:
    return NotificationRepository(session)


@router.get("", response_model=NotificationsOut, summary="Bildirishnomalar")
async def list_notifications(unread_only: bool = False, limit: int = Query(20, ge=1, le=50),
                             user: User = Depends(get_current_user),
                             repo: NotificationRepository = Depends(get_notification_repo)):
    items = await repo.list_for_user(user.id, limit, unread_only)
    return NotificationsOut(items=[NotificationOut.model_validate(n) for n in items],
                            unread_count=await repo.unread_count(user.id))


@router.get("/unread-count", response_model=UnreadCount, summary="O'qilmaganlar soni")
async def unread_count(user: User = Depends(get_current_user),
                       repo: NotificationRepository = Depends(get_notification_repo)):
    return UnreadCount(count=await repo.unread_count(user.id))


@router.post("/read-all", status_code=204, summary="Hammasi o'qildi")
async def read_all(user: User = Depends(get_current_user),
                   repo: NotificationRepository = Depends(get_notification_repo)):
    await repo.mark_all_read(user.id)
    return Response(status_code=204)


@router.post("/{notification_id}/read", status_code=204, summary="O'qildi",
             responses={404: {"model": ErrorResponse}})
async def read_one(notification_id: uuid.UUID, user: User = Depends(get_current_user),
                   repo: NotificationRepository = Depends(get_notification_repo)):
    if not await repo.mark_read(notification_id, user.id):
        raise AppError(404, "not_found", "Bildirishnoma topilmadi.")
    return Response(status_code=204)
