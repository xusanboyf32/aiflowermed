"""POST /api/v1/diagnoses — barg rasmlarini qabul qilib, tashxis qaytaradi."""

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from app.core.config import Settings, get_settings
from app.domain.schemas import (
    DiagnosisResponse,
    ErrorResponse,
    ImageQualityOut,
    QualityIssueOut,
)
from app.services.diagnosis_service import (
    DiagnosisService,
    ImageQualityError,
    UploadedImage,
)

router = APIRouter(prefix="/diagnoses", tags=["diagnoses"])


def get_service(request: Request) -> DiagnosisService:
    """Model ilova ishga tushganda bir marta yuklangan (app.state) — har so'rovda emas."""
    return request.app.state.diagnosis_service


def error(status_code: int, code: str, message: str, images=None) -> JSONResponse:
    body = ErrorResponse(code=code, message=message, images=images or [])
    return JSONResponse(status_code=status_code, content=body.model_dump())


@router.post(
    "",
    response_model=DiagnosisResponse,
    responses={413: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    summary="Barg rasmidan kasallikni aniqlash",
)
async def create_diagnosis(
    files: list[UploadFile] = File(..., description="1–5 ta barg rasmi (JPG/PNG)"),
    service: DiagnosisService = Depends(get_service),
    settings: Settings = Depends(get_settings),
):
    if len(files) > settings.max_images:
        return error(422, "too_many_images", f"Ko'pi bilan {settings.max_images} ta rasm yuboring.")

    max_bytes = int(settings.max_upload_mb * 1024 * 1024)
    images = []
    for f in files:
        data = await f.read(max_bytes + 1)          # cheksiz o'qimaslik uchun chegara bilan
        if len(data) > max_bytes:
            return error(413, "file_too_large",
                         f"{f.filename}: rasm {settings.max_upload_mb:g} MB dan katta.")
        images.append(UploadedImage(filename=f.filename, data=data))

    try:
        # Model CPU'ni band qiladi. async funksiya ichida to'g'ridan-to'g'ri chaqirilsa,
        # shu vaqt ichida server BOSHQA so'rovlarga javob bera olmaydi (event loop bloklanadi).
        # run_in_threadpool uni alohida thread'da bajaradi.
        return await run_in_threadpool(service.diagnose, images)
    except ImageQualityError as e:
        return error(422, "image_quality", "Rasm sifati yetarli emas. Ko'rsatmalarga qarab qayta oling.",
                     [ImageQualityOut(index=i, filename=name,
                                      issues=[QualityIssueOut(code=x.code.value, message=x.message)
                                              for x in issues])
                      for i, name, issues in e.problems])
