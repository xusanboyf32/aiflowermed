"""
Rasm tashxisi → chat uchun "topilma" (Finding).

Bazadagi Diagnosis yozuvidan chatga kerak bo'lgan hamma narsa bitta joyda hisoblanadi:
    diagnosed      → model topgan kasallik + uning kartochkasi
    reviewed       → agronom belgilagan xulosa + kartochkasi (agar bizning ro'yxatda bo'lsa);
                     yangi kasallik bo'lsa — agronom yozgan nomi, tavsifi, davolash usuli
    pending_review → kasallik NOMI YO'Q: model ishonchsiz, taxminni mijozga aytmaymiz
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from app.db.models import Diagnosis
from app.domain.diseases import disease_name
from app.domain.labels import label_name
from app.domain.schemas import DiagnosisStatus
from app.knowledge.cards import DiseaseCard, KnowledgeBase
from app.services.diagnosis_service import DiagnosisService, image_url

HEALTHY = "tomato_healthy"


@dataclass(frozen=True)
class NewDisease:
    name: str
    description: str
    treatment: str


@dataclass(frozen=True)
class Finding:
    diagnosis_id: uuid.UUID
    status: DiagnosisStatus
    disease_id: str | None          # pending_review'da None
    name: str | None
    confidence: float               # model ishonchi (agronom xulosasida ham — ma'lumot uchun)
    card: DiseaseCard | None        # tasdiqlangan kartochka bo'lmasa None
    message: str                    # mijozga qisqa holat matni ("Tahlil tayyor." / "...agronomga yuborildi")
    image_count: int = 0
    note: str | None = None         # agronom izohi
    new_disease: NewDisease | None = None    # agronom yozgan, ro'yxatimizda yo'q kasallik

    @property
    def healthy(self) -> bool:
        return self.disease_id == HEALTHY

    def public(self) -> dict:
        """SSE 'start' hodisasida frontendga: tashxis kartochkasini darhol chizish uchun."""
        return {"id": str(self.diagnosis_id), "status": self.status.value, "disease_id": self.disease_id,
                "name": self.name, "confidence": round(self.confidence, 4), "message": self.message,
                "result_url": f"/api/v1/diagnoses/{self.diagnosis_id}",
                "image_urls": [image_url(self.diagnosis_id, i) for i in range(self.image_count)]}


def finding_for(d: Diagnosis, knowledge: KnowledgeBase) -> Finding:
    status = DiagnosisStatus(d.status)
    new_disease = None
    if status == DiagnosisStatus.REVIEWED:
        disease_id, name = d.agronomist_label, label_name(d.agronomist_label)
        if d.proposal is not None:
            new_disease = NewDisease(d.proposal.name, d.proposal.description, d.proposal.treatment)
            name = d.proposal.name
    elif status == DiagnosisStatus.DIAGNOSED:
        disease_id, name = d.predicted_class, disease_name(d.predicted_class)
    else:
        disease_id = name = None
    return Finding(diagnosis_id=d.id, status=status, disease_id=disease_id, name=name,
                   confidence=d.confidence, card=knowledge.get(disease_id),
                   message=DiagnosisService.message_for(d), image_count=len(d.images),
                   note=d.agronomist_answer if status == DiagnosisStatus.REVIEWED else None,
                   new_disease=new_disease)
