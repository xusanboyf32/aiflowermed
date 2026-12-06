"""
POST /api/v1/diagnoses        — barg rasmlarini qabul qilib, tashxis qo'yadi va saqlaydi
GET  /api/v1/diagnoses/{id}   — saqlangan tashxisni ko'rsatadi (agronom javobi bilan)

Ikkalasida ham ?script=cyrl — javob kirillda (sukut bo'yicha latn — lotinda).
"""

import uuid

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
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
