"""API javoblari shakli (Pydantic). Frontend aynan shu tuzilmani kutadi."""

from enum import Enum

from pydantic import BaseModel, Field


class DiagnosisStatus(str, Enum):
    DIAGNOSED = "diagnosed"          # model ishonchli javob berdi
    NEEDS_REVIEW = "needs_review"    # agronom ko'rishi kerak


class DiseaseScore(BaseModel):
    disease_id: str = Field(examples=["tomato_late_blight"])
    name: str = Field(examples=["Fitoftoroz (kech fitoftoroz)"])
    probability: float = Field(ge=0, le=1, examples=[0.94])


class DiagnosisResponse(BaseModel):
    status: DiagnosisStatus
    message: str
    top: list[DiseaseScore]
    per_image: list[DiseaseScore]
    review_reasons: list[str]
    model: str
    images_count: int
    inference_ms: float


class QualityIssueOut(BaseModel):
    code: str
    message: str


class ImageQualityOut(BaseModel):
    index: int                       # nechanchi rasm (0 dan)
    filename: str | None
    issues: list[QualityIssueOut]


class ErrorResponse(BaseModel):
    code: str
    message: str
    images: list[ImageQualityOut] = []
