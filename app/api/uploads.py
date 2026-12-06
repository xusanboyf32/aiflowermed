"""
Yuklangan rasmlarni o'qish — /diagnoses va chatdagi rasm endpoint'i UMUMIY ishlatadi.

Bitta joyda bo'lgani uchun ikkala yo'lda ham chegaralar (soni, hajmi) va xato matnlari bir xil.
"""

from fastapi import UploadFile
from fastapi.responses import JSONResponse

from app.api.errors import error
from app.core.config import Settings
from app.core.errors import AppError
from app.domain.schemas import ImageQualityOut, QualityIssueOut
from app.i18n.localize import Script
from app.services.diagnosis_service import ImageQualityError, UploadedImage


async def read_images(files: list[UploadFile], settings: Settings) -> list[UploadedImage]:
    """Soni va hajmi tekshiriladi. Xato bo'lsa — AppError (global handler {code, message} qaytaradi)."""
    if len(files) > settings.max_images:
        raise AppError(422, "too_many_images", f"Ko'pi bilan {settings.max_images} ta rasm yuboring.")

    max_bytes = int(settings.max_upload_mb * 1024 * 1024)
    images = []
    for f in files:
        data = await f.read(max_bytes + 1)          # cheksiz o'qimaslik uchun chegara bilan
        if len(data) > max_bytes:
            raise AppError(413, "file_too_large", f"{f.filename}: rasm {settings.max_upload_mb:g} MB dan katta.")
        images.append(UploadedImage(filename=f.filename, data=data))
    return images


def quality_error(e: ImageQualityError, script: Script = Script.LATN) -> JSONResponse:
    """Sifatsiz rasmlar: qaysi rasm va nima muammo — har biri alohida (mijoz aynan shuni qayta oladi)."""
    return error(422, "image_quality", "Rasm sifati yetarli emas. Ko'rsatmalarga qarab qayta oling.",
                 [ImageQualityOut(index=i, filename=name,
                                  issues=[QualityIssueOut(code=x.code.value, message=x.message) for x in issues])
                  for i, name, issues in e.problems], script=script)
