"""
POST /api/v1/diagnoses        — barg rasmlarini qabul qilib, tashxis qo'yadi va saqlaydi
GET  /api/v1/diagnoses/{id}   — saqlangan tashxisni ko'rsatadi (agronom javobi bilan)
GET  /api/v1/diagnoses/{id}/images/{n} — yuborilgan n-rasm (chat tarixi, natija sahifasi uchun)

Ikkalasida ham ?script=cyrl — javob kirillda (sukut bo'yicha latn — lotinda).
"""

import uuid

from pathlib import PurePosixPath

from fastapi import APIRouter, Depends, File, Path, Query, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from app.api.deps import get_repo, get_service
from app.api.errors import error
from app.api.uploads import quality_error, read_images
from app.core.config import Settings, get_settings
from app.domain.schemas import DiagnosisResponse, ErrorResponse
from app.i18n.localize import Script, localize_response
from app.repositories.diagnosis_repo import DiagnosisNotFound, DiagnosisRepository
from app.services.diagnosis_service import (
    DiagnosisService,
    ImageQualityError,
)

router = APIRouter(prefix="/diagnoses", tags=["diagnoses"])

ScriptParam = Query(Script.LATN, description="Javob yozuvi: latn — lotin, cyrl — кирилл")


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
    script: Script = ScriptParam,
):
    images = await read_images(files, settings)
    try:
        # Model CPU'ni band qiladi → alohida thread'da (event loop bloklanmasligi uchun)
        analysis = await run_in_threadpool(service.analyze, images)
    except ImageQualityError as e:
        return quality_error(e, script)

    diagnosis = await service.save(repo, analysis, images)
    return localize_response(service.to_response(diagnosis, base_url(request)), script)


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
    script: Script = ScriptParam,
):
    try:
        diagnosis = await repo.get(diagnosis_id)
    except DiagnosisNotFound:
        return error(404, "not_found", "Bunday tashxis topilmadi. Havolani tekshiring.", script=script)
    return localize_response(service.to_response(diagnosis, base_url(request)), script)


MEDIA_TYPES = {".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}


@router.get(
    "/{diagnosis_id}/images/{position}",
    response_class=Response,
    responses={200: {"content": {"image/jpeg": {}, "image/png": {}, "image/webp": {}}},
               404: {"model": ErrorResponse}},
    summary="Yuborilgan rasm",
)
async def get_image(diagnosis_id: uuid.UUID, position: int = Path(ge=0, le=20),
                    service: DiagnosisService = Depends(get_service),
                    repo: DiagnosisRepository = Depends(get_repo)):
    """
    Kirish qoidasi tashxis sahifasi bilan bir xil: tashxis ID'si — taxmin qilib bo'lmaydigan maxfiy havola (UUID).
    nosniff — brauzer faylni "rasm emas, HTML" deb taxmin qilib ishga tushirmasin.
    """
    not_found = error(404, "not_found", "Rasm topilmadi.")
    try:
        d = await repo.get(diagnosis_id)
    except DiagnosisNotFound:
        return not_found
    image = next((im for im in d.images if im.position == position), None)
    if image is None:
        return not_found
    try:
        data = await run_in_threadpool(service.storage.read, image.storage_path)
    except (FileNotFoundError, ValueError):
        return not_found
    media_type = MEDIA_TYPES.get(PurePosixPath(image.storage_path).suffix, "application/octet-stream")
    return Response(data, media_type=media_type, headers={
        "Cache-Control": "private, max-age=86400",     # rasm o'zgarmaydi — brauzer qayta yuklamasin
        "X-Content-Type-Options": "nosniff",
    })

