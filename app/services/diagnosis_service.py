"""
Tashxis qo'yish — biznes mantiq.

Ikki bosqich, ikki xil ish:
    analyze()  — CPU ishi (sifat + model). Sinxron, thread'da bajariladi.
    save()     — I/O ishi (disk + baza). Asinxron.
Ajratilganining sababi: CPU ishi event loop'ni band qilmasligi kerak, baza esa async.

API qatlami (router) faqat HTTP bilan ishlaydi. Qarorlar shu yerda:
sifat yomon bo'lsa nima qilinadi, qachon agronomga yuboriladi, natija qanday ko'rinadi.
"""

from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi.concurrency import run_in_threadpool

from app.ai.vision.classifier import LeafClassifier, Prediction
from app.ai.vision.quality import Issue, QualityReport, check_quality, load_image
from app.db.models import Diagnosis, DiagnosisImage, DiagnosisStatusDB
from app.domain.diseases import disease_name
from app.domain.schemas import (
    Advice,
    AdviceSource,
    AgronomistAnswer,
    DiagnosisResponse,
    DiagnosisStatus,
    DiseaseScore,
    NewDiseaseOut,
    PerImageScore,
)
from app.domain.labels import NOT_TOMATO_LEAF, UNDETERMINED, UNKNOWN_DISEASE, label_name
from app.knowledge.cards import DISCLAIMER, KnowledgeBase, render_text
from app.repositories.diagnosis_repo import DiagnosisRepository
from app.storage.local import LocalImageStorage

log = logging.getLogger("diagnosis")

MESSAGES = {
    DiagnosisStatus.DIAGNOSED: "Tahlil tayyor.",
    DiagnosisStatus.PENDING_REVIEW: ("Model aniq javob bera olmadi. Rasmlaringiz agronomga yuborildi — "
                                     "javob shu sahifada paydo bo'ladi."),
    DiagnosisStatus.REVIEWED: "Agronom javob berdi.",
}

# Agronom xulosasiga qarab mijozga boshqacha xabar
REVIEWED_MESSAGES = {
    NOT_TOMATO_LEAF: ("🚫 Yuborilgan rasm pomidor bargiga o'xshamaydi. Iltimos, bitta pomidor bargini "
                      "yorug' joyda, oddiy fonda yaqindan suratga olib qayta yuboring."),
    UNDETERMINED: ("Agronom rasmdan kasallikni aniq aniqlay olmadi. Bargni yaqinroqdan, yorug' joyda, "
                   "oddiy fonda qayta suratga oling."),
    UNKNOWN_DISEASE: "Agronom javob berdi: bu bizning ro'yxatda yo'q kasallik — tavsif va tavsiya pastda.",
}


@dataclass
class UploadedImage:
    filename: str | None
    data: bytes


@dataclass
class Analysis:
    prediction: Prediction
    quality: list[QualityReport]


def image_url(diagnosis_id: uuid.UUID, position: int, base_url: str = "") -> str:
    return f"{base_url}/api/v1/diagnoses/{diagnosis_id}/images/{position}"


def as_utc(dt: datetime) -> datetime:
    """Bazadagi vaqt doim UTC. Ba'zi bazalar (SQLite) vaqt mintaqasini saqlamaydi — qaytarib qo'yamiz."""
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


class ImageQualityError(Exception):
    """Bir yoki bir nechta rasm sifat tekshiruvidan o'tmadi."""

    def __init__(self, problems: list[tuple[int, str | None, list[Issue]]]):
        self.problems = problems
        super().__init__(f"{len(problems)} ta rasm sifatsiz")


class DiagnosisService:
    def __init__(self, classifier: LeafClassifier, storage: LocalImageStorage,
                 knowledge: KnowledgeBase | None = None):
        self.classifier = classifier
        self.storage = storage
        self.knowledge = knowledge or KnowledgeBase({})

    # ───────────── 1. CPU: sifat + model (sinxron) ─────────────

    def analyze(self, images: list[UploadedImage]) -> Analysis:
        # HAR BIR rasm tekshiriladi, xatolar birdaniga qaytariladi
        reports = [check_quality(img.data) for img in images]
        problems = [(i, img.filename, r.issues)
                    for i, (img, r) in enumerate(zip(images, reports)) if not r.ok]
        if problems:
            log.info("rad etildi: %s", [(i, [x.code.value for x in iss]) for i, _, iss in problems])
            raise ImageQualityError(problems)

        t0 = time.perf_counter()
        prediction = self.classifier.predict([load_image(img.data) for img in images])
        log.info("tashxis: model=%s top=%s p=%.3f review=%s rasmlar=%d %.0fms",
                 prediction.model_name, prediction.best.class_id, prediction.best.probability,
                 prediction.needs_review, len(images), (time.perf_counter() - t0) * 1000)
        return Analysis(prediction=prediction, quality=reports)

    # ───────────── 2. I/O: disk + baza (asinxron) ─────────────

    async def save(self, repo: DiagnosisRepository, analysis: Analysis,
                   images: list[UploadedImage]) -> Diagnosis:
        p = analysis.prediction
        diagnosis_id = uuid.uuid4()
        status = DiagnosisStatusDB.PENDING_REVIEW if p.needs_review else DiagnosisStatusDB.DIAGNOSED

        rows = []
        for i, (img, score, quality) in enumerate(zip(images, p.per_image, analysis.quality)):
            path = await run_in_threadpool(self.storage.save, diagnosis_id, i, img.data, img.filename)
            rows.append(DiagnosisImage(
                position=i, storage_path=path, original_filename=img.filename,
                predicted_class=score.class_id, confidence=score.probability, quality=quality.metrics,
            ))

        diagnosis = Diagnosis(
            id=diagnosis_id, status=status.value, model_name=p.model_name,
            predicted_class=p.best.class_id, confidence=p.best.probability,
            top=[{"disease_id": s.class_id, "probability": s.probability} for s in p.top],
            review_reasons=[r.value for r in p.review_reasons],
        )
        return await repo.add(diagnosis, rows)

    # ───────────── 3. Bazadagi yozuv → API javobi ─────────────

    def advice(self, d: Diagnosis) -> Advice | None:
        """
        Qaysi kartochka ko'rsatiladi:
            diagnosed      → model topgan kasallik kartochkasi
            reviewed       → agronom belgilagan kasallik kartochkasi + uning izohi
            pending_review → hech narsa (model ishonchsiz — noto'g'ri davolashni tavsiya qilmaymiz)
        """
        status = DiagnosisStatus(d.status)
        if status == DiagnosisStatus.DIAGNOSED:
            card = self.knowledge.get(d.predicted_class)
            if card is None:
                return None
            text = render_text(card, probability=d.confidence)
            source = AdviceSource.MODEL
        elif status == DiagnosisStatus.REVIEWED:
            card = self.knowledge.get(d.agronomist_label)
            if card is None:            # "yangi kasallik" yoki "aniqlab bo'lmaydi" — faqat agronom matni
                return None
            text = render_text(card, by_agronomist=True, agronomist_note=d.agronomist_answer)
            source = AdviceSource.AGRONOMIST
        else:
            return None
        return Advice(disease_id=card.id, source=source, approved=card.approved, text=text, card=card)

    @staticmethod
    def message_for(d: Diagnosis) -> str:
        status = DiagnosisStatus(d.status)
        if status == DiagnosisStatus.REVIEWED:
            return REVIEWED_MESSAGES.get(d.agronomist_label, MESSAGES[status])
        return MESSAGES[status]

    @staticmethod
    def agronomist_for(d: Diagnosis) -> AgronomistAnswer | None:
        if d.status != DiagnosisStatus.REVIEWED.value or not d.reviewed_at or not d.agronomist_label:
            return None
        new_disease = None
        if d.proposal is not None:
            new_disease = NewDiseaseOut(name=d.proposal.name, description=d.proposal.description,
                                        treatment=d.proposal.treatment, disclaimer=DISCLAIMER)
        return AgronomistAnswer(label=d.agronomist_label, label_name=label_name(d.agronomist_label),
                                note=d.agronomist_answer, new_disease=new_disease,
                                answered_at=as_utc(d.reviewed_at))

    def to_response(self, d: Diagnosis, base_url: str = "") -> DiagnosisResponse:
        """POST ham, GET ham AYNAN shu funksiya orqali javob beradi — ikkalasi bir xil ko'rinadi."""
        status = DiagnosisStatus(d.status)

        def score(disease_id: str, probability: float) -> DiseaseScore:
            return DiseaseScore(disease_id=disease_id, name=disease_name(disease_id),
                                probability=probability)

        return DiagnosisResponse(
            id=d.id,
            status=status,
            message=self.message_for(d),
            created_at=as_utc(d.created_at),
            result_url=f"{base_url}/api/v1/diagnoses/{d.id}",
            top=[score(t["disease_id"], t["probability"]) for t in d.top],
            per_image=[PerImageScore(disease_id=im.predicted_class, name=disease_name(im.predicted_class),
                                     probability=im.confidence, agronomist_label=im.agronomist_label,
                                     agronomist_label_name=label_name(im.agronomist_label))
                       for im in d.images],
            review_reasons=list(d.review_reasons),
            agronomist=self.agronomist_for(d),
            advice=self.advice(d),
            model=d.model_name,
            images_count=len(d.images),
            image_urls=[image_url(d.id, im.position, base_url) for im in d.images],
        )
