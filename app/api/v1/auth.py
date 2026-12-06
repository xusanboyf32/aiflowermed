"""
POST /api/v1/auth/register — ro'yxatdan o'tish (username + parol)
POST /api/v1/auth/login    — kirish: access token (javobda) + refresh token (httpOnly cookie)
POST /api/v1/auth/refresh  — yangi access token (cookie'dagi refresh token bilan; rotation)
POST /api/v1/auth/logout   — chiqish: shu qurilmadagi sessiya bekor, cookie o'chiriladi
GET  /api/v1/auth/me       — joriy foydalanuvchi (Authorization: Bearer <access token>)
PATCH /api/v1/auth/me      — profil: ism, familiya, telefon (faqat yuborilgan maydonlar)
POST /api/v1/auth/change-password — parolni o'zgartirish (boshqa qurilmalar chiqarib yuboriladi)

Xatolar (AuthError) main.py dagi umumiy handler orqali {code, message} ko'rinishida qaytadi.
"""

from fastapi import APIRouter, Cookie, Depends, Request, Response

from app.api.deps import (
    client_ip,
    get_auth_service,
    get_current_user,
    get_throttle_repo,
    get_token_repo,
    get_user_repo,
)
from app.auth.cookies import REFRESH_COOKIE, clear_refresh_cookie, set_refresh_cookie
from app.auth.schemas import (
    ChangePasswordRequest,
    LoginRequest,
    ProfileUpdate,
    RegisterRequest,
    TokenResponse,
    UserOut,
)
from app.auth.service import AuthService, LoginResult
from app.core.config import Settings, get_settings
from app.db.models import User
from app.domain.schemas import ErrorResponse
from app.repositories.throttle_repo import ThrottleRepository
from app.repositories.token_repo import RefreshTokenRepository
from app.repositories.user_repo import UserRepository

router = APIRouter(prefix="/auth", tags=["auth"])

RefreshCookie = Cookie(None, alias=REFRESH_COOKIE, include_in_schema=False)


def _token_response(result: LoginResult, response: Response, settings: Settings) -> TokenResponse:
    set_refresh_cookie(response, result.refresh_token, result.refresh_expires_in, settings.cookie_secure)
    return TokenResponse(access_token=result.access_token, expires_in=result.access_expires_in,
                         user=UserOut.model_validate(result.user))


@router.post("/register", response_model=UserOut, status_code=201,
             responses={409: {"model": ErrorResponse}, 422: {"model": ErrorResponse},
                        429: {"model": ErrorResponse}},
             summary="Ro'yxatdan o'tish")
async def register(body: RegisterRequest, request: Request,
                   repo: UserRepository = Depends(get_user_repo),
                   throttle: ThrottleRepository = Depends(get_throttle_repo),
                   service: AuthService = Depends(get_auth_service)):
    user = await service.register(repo, body.username, body.password, throttle, client_ip(request))
    return UserOut.model_validate(user)


@router.post("/login", response_model=TokenResponse,
             responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse},
                        429: {"model": ErrorResponse}},
             summary="Kirish")
async def login(body: LoginRequest, request: Request, response: Response,
                users: UserRepository = Depends(get_user_repo),
                tokens: RefreshTokenRepository = Depends(get_token_repo),
                throttle: ThrottleRepository = Depends(get_throttle_repo),
                service: AuthService = Depends(get_auth_service),
                settings: Settings = Depends(get_settings)):
    result = await service.login(users, tokens, body.username, body.password, throttle, client_ip(request))
    return _token_response(result, response, settings)


@router.post("/refresh", response_model=TokenResponse, responses={401: {"model": ErrorResponse}},
             summary="Access tokenni yangilash (refresh cookie bilan)")
async def refresh(response: Response, refresh_token: str | None = RefreshCookie,
                  users: UserRepository = Depends(get_user_repo),
                  tokens: RefreshTokenRepository = Depends(get_token_repo),
                  service: AuthService = Depends(get_auth_service),
                  settings: Settings = Depends(get_settings)):
    result = await service.refresh(users, tokens, refresh_token)
    return _token_response(result, response, settings)


@router.post("/logout", status_code=204, summary="Chiqish")
async def logout(refresh_token: str | None = RefreshCookie,
                 tokens: RefreshTokenRepository = Depends(get_token_repo),
                 service: AuthService = Depends(get_auth_service),
                 settings: Settings = Depends(get_settings)):
    await service.logout(tokens, refresh_token)
    response = Response(status_code=204)
    clear_refresh_cookie(response, settings.cookie_secure)
    return response


@router.get("/me", response_model=UserOut, responses={401: {"model": ErrorResponse}},
            summary="Joriy foydalanuvchi")
async def me(user: User = Depends(get_current_user)):
    return UserOut.model_validate(user)


@router.patch("/me", response_model=UserOut,
              responses={401: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
              summary="Profilni o'zgartirish")
async def update_me(body: ProfileUpdate, user: User = Depends(get_current_user),
                    users: UserRepository = Depends(get_user_repo),
                    service: AuthService = Depends(get_auth_service)):
    # exclude_unset — faqat mijoz haqiqatan YUBORGAN maydonlar (yuborilmagani o'zgarmaydi)
    return UserOut.model_validate(await service.update_profile(users, user, body.model_dump(exclude_unset=True)))


@router.post("/change-password", response_model=TokenResponse,
             responses={400: {"model": ErrorResponse}, 401: {"model": ErrorResponse},
                        422: {"model": ErrorResponse}, 429: {"model": ErrorResponse}},
             summary="Parolni o'zgartirish")
async def change_password(body: ChangePasswordRequest, request: Request,
                          refresh_token: str | None = RefreshCookie,
                          user: User = Depends(get_current_user),
                          users: UserRepository = Depends(get_user_repo),
                          tokens: RefreshTokenRepository = Depends(get_token_repo),
                          throttle: ThrottleRepository = Depends(get_throttle_repo),
                          service: AuthService = Depends(get_auth_service)):
    result = await service.change_password(users, tokens, user, body.old_password, body.new_password,
                                           refresh_token, throttle, client_ip(request))
    # Joriy qurilma: refresh cookie o'sha (sessiya davom etadi), access token — yangi
    return TokenResponse(access_token=result.access_token, expires_in=result.access_expires_in,
                         user=UserOut.model_validate(result.user))
