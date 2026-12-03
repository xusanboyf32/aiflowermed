"""API javoblari shakli (Pydantic). Frontend aynan shu tuzilmani kutadi."""

import uuid
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class DiagnosisStatus(str, Enum):
    DIAGNOSED = "diagnosed"              # model ishonchli javob berdi
    PENDING_REVIEW = "pending_review"    # agronom javobini kutyapti
    REVIEWED = "reviewed"                # agronom javob berdi


class DiseaseScore(BaseModel):
    disease_id: str = Field(examples=["tomato_late_blight"])
    name: str = Field(examples=["Fitoftoroz (kech fitoftoroz)"])
    probability: float = Field(ge=0, le=1, examples=[0.94])


class AgronomistAnswer(BaseModel):
    answer: str
    answered_at: datetime


class DiagnosisResponse(BaseModel):
    id: uuid.UUID
    status: DiagnosisStatus
    message: str
    created_at: datetime
    result_url: str                      # shu havola orqali natijani keyin ham ko'rish mumkin
    top: list[DiseaseScore]
    per_image: list[DiseaseScore]
    review_reasons: list[str]
    agronomist: AgronomistAnswer | None = None
    model: str
    images_count: int


class QualityIssueOut(BaseModel):
    code: str
    message: str


class ImageQualityOut(BaseModel):
    index: int                           # nechanchi rasm (0 dan)
    filename: str | None
    issues: list[QualityIssueOut]


class ErrorResponse(BaseModel):
    code: str
    message: str
    images: list[ImageQualityOut] = []
