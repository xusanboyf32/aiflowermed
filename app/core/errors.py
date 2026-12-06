"""
Mijozga ko'rsatiladigan xato — butun ilova uchun bitta tur.

Servis qatlami HTTP haqida bilmaydi, lekin "nima bo'ldi"ni biladi: AppError(404, "not_found", "...").
main.py dagi handler uni {code, message} JSON javobiga aylantiradi (?script=cyrl bo'lsa — kirillda).
"""


class AppError(Exception):
    def __init__(self, status_code: int, code: str, message: str, clear_cookie: bool = False,
                 retry_after: int | None = None):
        self.status_code, self.code, self.message = status_code, code, message
        self.clear_cookie = clear_cookie        # auth: yaroqsiz refresh cookie'ni ham o'chirish
        self.retry_after = retry_after          # 429 da: necha soniyadan keyin (Retry-After sarlavhasi)
        super().__init__(message)
