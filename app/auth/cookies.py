"""
Refresh token cookie — bir joyda: login ham, refresh ham, logout ham shu funksiyalarni ishlatadi.
(Sozlamalar uch joyda har xil bo'lib qolsa, brauzer cookie'ni o'chirmay qo'yishi mumkin.)
"""

from fastapi import Response

REFRESH_COOKIE = "aifm_refresh"
# Cookie faqat /auth/... manzillariga yuboriladi: diagnoses, chat so'rovlarida u umuman ketmaydi
REFRESH_COOKIE_PATH = "/api/v1/auth"


def set_refresh_cookie(response: Response, raw_token: str, max_age: int, secure: bool) -> None:
    response.set_cookie(
        REFRESH_COOKIE, raw_token,
        max_age=max_age,
        httponly=True,          # JavaScript o'qiy olmaydi → XSS bilan o'g'irlab bo'lmaydi
        secure=secure,          # faqat HTTPS orqali (lokalda .env da false)
        samesite="strict",      # boshqa saytdan kelgan so'rovga qo'shilmaydi (CSRF'ga qarshi)
        path=REFRESH_COOKIE_PATH,
    )


def clear_refresh_cookie(response: Response, secure: bool) -> None:
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_COOKIE_PATH, httponly=True,
                           secure=secure, samesite="strict")
