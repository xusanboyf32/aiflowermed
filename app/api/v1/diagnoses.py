"""
POST /api/v1/diagnoses        — barg rasmlarini qabul qilib, tashxis qo'yadi va saqlaydi
GET  /api/v1/diagnoses/{id}   — saqlangan tashxisni ko'rsatadi (agronom javobi bilan)
"""

import uuid

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from app.api.deps import get_repo, get_service
from app.core.config import Settings, get_settings
from app.domain.schemas import (
    DiagnosisResponse,
    ErrorResponse,
    ImageQualityOut,
    QualityIssueOut,
)
from app.repositories.diagnosis_repo import DiagnosisNotFound, DiagnosisRepository
from app.services.diagnosis_service import (
    DiagnosisService,
    ImageQualityError,
    UploadedImage,
)

router = APIRouter(prefix="/diagnoses", tags=["diagnoses"])


def error(status_code: int, code: str, message: str, images=None) -> JSONResponse:
    body = ErrorResponse(code=code, message=message, images=images or [])
    return JSONResponse(status_code=status_code, content=body.model_dump())


def base_url(request: Request) -> str:
    return str(request.base_url).rstrip("/")


@router.post(
    "",
    response_model=DiagnosisResponse,
    status_code=201,
    responses={413: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    summary="Barg rasmidan kasallikni aniqlash",
)
async def create_diagnosis(
    request: Request,
    files: list[UploadFile] = File(..., description="1–5 ta barg rasmi (JPG/PNG)"),
    service: DiagnosisService = Depends(get_service),
    repo: DiagnosisRepository = Depends(get_repo),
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
        # Model CPU'ni band qiladi → alohida thread'da (event loop bloklanmasligi uchun)
        analysis = await run_in_threadpool(service.analyze, images)
    except ImageQualityError as e:
        return error(422, "image_quality", "Rasm sifati yetarli emas. Ko'rsatmalarga qarab qayta oling.",
                     [ImageQualityOut(index=i, filename=name,
                                      issues=[QualityIssueOut(code=x.code.value, message=x.message)
                                              for x in issues])
                      for i, name, issues in e.problems])

    diagnosis = await service.save(repo, analysis, images)
    return service.to_response(diagnosis, base_url(request))


@router.get(
    "/{diagnosis_id}",
    response_model=DiagnosisResponse,
    responses={404: {"model": ErrorResponse}},
    summary="Tashxis natijasi (agronom javobi bilan)",
)
async def get_diagnosis(
    diagnosis_id: uuid.UUID,
    request: Request,
    service: DiagnosisService = Depends(get_service),
    repo: DiagnosisRepository = Depends(get_repo),
):
    try:
        diagnosis = await repo.get(diagnosis_id)
    except DiagnosisNotFound:
        return error(404, "not_found", "Bunday tashxis topilmadi. Havolani tekshiring.")
    return service.to_response(diagnosis, base_url(request))
