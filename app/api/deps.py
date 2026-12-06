"""
Endpoint'lar uchun umumiy "bog'liqliklar" (Depends).

Model va baza ulanishlari ilova ishga tushganda BIR MARTA yaratiladi (app.state'da turadi).
Har bir so'rov faqat ulardan foydalanadi — qayta yaratmaydi.
"""

from collections.abc import AsyncIterator

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.service import AuthService
from app.db.models import User
from app.repositories.conversation_repo import ConversationRepository
from app.repositories.diagnosis_repo import DiagnosisRepository
from app.repositories.throttle_repo import ThrottleRepository
from app.repositories.token_repo import RefreshTokenRepository
from app.repositories.user_repo import UserRepository
from app.services.diagnosis_service import DiagnosisService


def get_service(request: Request) -> DiagnosisService:
    return request.app.state.diagnosis_service


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    # Har bir so'rovga BITTA sessiya: FastAPI bir so'rov ichida Depends natijasini keshlaydi,
    # shuning uchun get_user_repo va get_token_repo aynan shu sessiyani oladi (bitta tranzaksiya).
    async with request.app.state.session_factory() as session:
        yield session


def get_repo(session: AsyncSession = Depends(get_session)) -> DiagnosisRepository:
    return DiagnosisRepository(session)


def get_user_repo(session: AsyncSession = Depends(get_session)) -> UserRepository:
    return UserRepository(session)


def get_token_repo(session: AsyncSession = Depends(get_session)) -> RefreshTokenRepository:
    return RefreshTokenRepository(session)


def get_conversation_repo(session: AsyncSession = Depends(get_session)) -> ConversationRepository:
    return ConversationRepository(session)


def get_throttle_repo(session: AsyncSession = Depends(get_session)) -> ThrottleRepository:
    return ThrottleRepository(session)


def client_ip(request: Request) -> str:
    """
    So'rov qaysi IP'dan kelgani. Hozir — to'g'ridan-to'g'ri ulanish manzili.
    Serverda nginx orqasida turganda uvicorn'ni --proxy-headers bilan ishga tushirish kerak,
    aks holda hamma so'rov nginx IP'sidan (127.0.0.1) kelgandek ko'rinadi (deploy bosqichida).
    """
    return request.client.host if request.client else "unknown"


def get_auth_service(request: Request) -> AuthService:
    return request.app.state.auth_service


# auto_error=False: token bo'lmasa FastAPI'ning o'z 403 xatosi emas, bizning 401 javobimiz chiqsin
_bearer = HTTPBearer(auto_error=False, description="Login javobidagi access_token")


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    users: UserRepository = Depends(get_user_repo),
) -> User:
    """Himoyalangan endpoint'lar uchun: user = Depends(get_current_user)."""
    service: AuthService = request.app.state.auth_service
    return await service.current_user(users, credentials.credentials if credentials else None)
