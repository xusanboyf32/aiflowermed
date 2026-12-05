"""
POST /api/v1/auth/register — ro'yxatdan o'tish (username + parol)

Keyingi bosqichlarda: login, refresh, logout, me.
"""

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_user_repo
from app.api.errors import error
from app.auth.schemas import RegisterRequest, UserOut
from app.auth.service import AuthError, AuthService
from app.domain.schemas import ErrorResponse
from app.i18n.localize import Script
from app.repositories.user_repo import UserRepository

router = APIRouter(prefix="/auth", tags=["auth"])
service = AuthService()

ScriptParam = Query(Script.LATN, description="Xato xabari yozuvi: latn — lotin, cyrl — кирилл")


@router.post(
    "/register",
    response_model=UserOut,
    status_code=201,
    responses={409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    summary="Ro'yxatdan o'tish",
)
async def register(body: RegisterRequest, repo: UserRepository = Depends(get_user_repo),
                   script: Script = ScriptParam):
    try:
        user = await service.register(repo, body.username, body.password)
    except AuthError as e:
        return error(e.status_code, e.code, e.message, script=script)
    return UserOut.model_validate(user)
