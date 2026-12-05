"""Hamma endpoint'lar uchun bir xil xato javobi: {code, message, images}. Kirillda ham bo'lishi mumkin."""

from fastapi.responses import JSONResponse

from app.domain.schemas import ErrorResponse
from app.i18n.localize import Script, localize_error


def error(status_code: int, code: str, message: str, images=None,
          script: Script = Script.LATN) -> JSONResponse:
    body = localize_error(ErrorResponse(code=code, message=message, images=images or []), script)
    return JSONResponse(status_code=status_code, content=body.model_dump())
