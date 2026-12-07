"""API javoblari shakli (Pydantic). Frontend aynan shu tuzilmani kutadi."""

import uuid
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field

from app.knowledge.cards import DiseaseCard


class DiagnosisStatus(str, Enum):
    DIAGNOSED = "diagnosed"              # model ishonchli javob berdi
    PENDING_REVIEW = "pending_review"    # agronom javobini kutyapti
    REVIEWED = "reviewed"                # agronom javob berdi


class DiseaseScore(BaseModel):
    disease_id: str = Field(examples=["tomato_late_blight"])
    name: str = Field(examples=["Fitoftoroz (kech fitoftoroz)"])
    probability: float = Field(ge=0, le=1, examples=[0.94])


class PerImageScore(DiseaseScore):
    """Har bir rasm: model nima dedi va (javob bergan bo'lsa) agronom nima dedi."""
    agronomist_label: str | None = None
    agronomist_label_name: str | None = None


class NewDiseaseOut(BaseModel):
    """Ro'yxatda yo'q kasallik — agronom yozgan ma'lumot."""
    name: str
    description: str
    treatment: str
    disclaimer: str


class AgronomistAnswer(BaseModel):
    label: str = Field(examples=["tomato_late_blight"])     # umumiy xulosa
    label_name: str = Field(examples=["Fitoftoroz (kech fitoftoroz)"])
    note: str | None = None                                 # qisqa izoh (ixtiyoriy)
    new_disease: NewDiseaseOut | None = None
    answered_at: datetime


class AdviceSource(str, Enum):
    MODEL = "model"                      # model ishonchli topdi
    AGRONOMIST = "agronomist"            # agronom belgilagan kasallik


class Advice(BaseModel):
    """Kasallik haqida to'liq ma'lumot va nima qilish kerakligi (bilim bazasidan)."""
    disease_id: str
    source: AdviceSource
    approved: bool                       # False bo'lsa — hali agronom tekshirmagan qoralama
    text: str                            # tayyor matn: sayt, Telegram yoki chatda shundayligicha chiqadi
    card: DiseaseCard                    # tuzilgan ko'rinishi: frontend bo'limlarni o'zi chizishi uchun


class DiagnosisResponse(BaseModel):
    id: uuid.UUID
    status: DiagnosisStatus
    message: str
    created_at: datetime
    result_url: str                      # shu havola orqali natijani keyin ham ko'rish mumkin
    top: list[DiseaseScore]
    per_image: list[PerImageScore]
    review_reasons: list[str]
    agronomist: AgronomistAnswer | None = None
    advice: Advice | None = None         # pending_review da bo'sh: taxminiy davolashni ko'rsatmaymiz
    model: str
    images_count: int
    image_urls: list[str] = []           # yuborilgan rasmlar (chat tarixida, natija sahifasida ko'rsatish uchun)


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
