"""
Endpoint'lar uchun umumiy "bog'liqliklar" (Depends).

Model va baza ulanishlari ilova ishga tushganda BIR MARTA yaratiladi (app.state'da turadi).
Har bir so'rov faqat ulardan foydalanadi — qayta yaratmaydi.
"""

from collections.abc import AsyncIterator

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.diagnosis_repo import DiagnosisRepository
from app.repositories.user_repo import UserRepository
from app.services.diagnosis_service import DiagnosisService


def get_service(request: Request) -> DiagnosisService:
    return request.app.state.diagnosis_service


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    # Har bir so'rovga alohida sessiya; so'rov tugagach avtomatik yopiladi
    async with request.app.state.session_factory() as session:
        yield session


async def get_repo(request: Request) -> AsyncIterator[DiagnosisRepository]:
    async for session in get_session(request):
        yield DiagnosisRepository(session)


async def get_user_repo(request: Request) -> AsyncIterator[UserRepository]:
    async for session in get_session(request):
        yield UserRepository(session)
