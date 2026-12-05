"""
POST /api/v1/auth/register — ro'yxatdan o'tish (username + parol)
POST /api/v1/auth/login    — kirish: access token (javobda) + refresh token (httpOnly cookie)
GET  /api/v1/auth/me       — joriy foydalanuvchi (Authorization: Bearer <access token>)

Xatolar (AuthError) main.py dagi umumiy handler orqali {code, message} ko'rinishida qaytadi.
"""

from fastapi import APIRouter, Depends, Response

from app.api.deps import get_auth_service, get_current_user, get_token_repo, get_user_repo
from app.auth.schemas import LoginRequest, RegisterRequest, TokenResponse, UserOut
from app.auth.service import AuthService
from app.core.config import Settings, get_settings
from app.db.models import User
from app.domain.schemas import ErrorResponse
from app.repositories.token_repo import RefreshTokenRepository
from app.repositories.user_repo import UserRepository

router = APIRouter(prefix="/auth", tags=["auth"])

REFRESH_COOKIE = "aifm_refresh"
# Cookie faqat /auth/... manzillariga yuboriladi: diagnoses, chat so'rovlarida u umuman ketmaydi
REFRESH_COOKIE_PATH = "/api/v1/auth"


@router.post("/register", response_model=UserOut, status_code=201,
             responses={409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
             summary="Ro'yxatdan o'tish")
async def register(body: RegisterRequest, repo: UserRepository = Depends(get_user_repo),
                   service: AuthService = Depends(get_auth_service)):
    return UserOut.model_validate(await service.register(repo, body.username, body.password))


@router.post("/login", response_model=TokenResponse,
             responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
             summary="Kirish")
async def login(body: LoginRequest, response: Response,
                users: UserRepository = Depends(get_user_repo),
                tokens: RefreshTokenRepository = Depends(get_token_repo),
                service: AuthService = Depends(get_auth_service),
                settings: Settings = Depends(get_settings)):
    result = await service.login(users, tokens, body.username, body.password)
    response.set_cookie(
        REFRESH_COOKIE, result.refresh_token,
        max_age=result.refresh_expires_in,
        httponly=True,                  # JavaScript o'qiy olmaydi → XSS bilan o'g'irlab bo'lmaydi
        secure=settings.cookie_secure,  # faqat HTTPS orqali (lokalda .env da false)
        samesite="strict",              # boshqa saytdan kelgan so'rovga qo'shilmaydi (CSRF'ga qarshi)
        path=REFRESH_COOKIE_PATH,
    )
    return TokenResponse(access_token=result.access_token, expires_in=result.access_expires_in,
                         user=UserOut.model_validate(result.user))


@router.get("/me", response_model=UserOut, responses={401: {"model": ErrorResponse}},
            summary="Joriy foydalanuvchi")
async def me(user: User = Depends(get_current_user)):
    return UserOut.model_validate(user)
