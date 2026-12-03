"""
Tashxis qo'yish — biznes mantiq.

API qatlami (router) faqat HTTP bilan ishlaydi: fayllarni qabul qiladi, javob qaytaradi.
Qaror qabul qilish shu yerda: sifat yomon bo'lsa nima qilinadi, qachon agronomga yuboriladi.
Shuning uchun bu sinfni HTTP'siz, oddiy Python'da test qilish mumkin.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from app.ai.vision.classifier import LeafClassifier, Prediction
from app.ai.vision.quality import Issue, check_quality, load_image
from app.domain.diseases import disease_name
from app.domain.schemas import DiagnosisResponse, DiagnosisStatus, DiseaseScore

log = logging.getLogger("diagnosis")

MSG_DIAGNOSED = "Tahlil tayyor."
MSG_REVIEW = ("Model aniq javob bera olmadi. Rasmlaringiz agronomga yuboriladi — "
              "javob tez orada keladi.")


@dataclass
class UploadedImage:
    filename: str | None
    data: bytes


class ImageQualityError(Exception):
    """Bir yoki bir nechta rasm sifat tekshiruvidan o'tmadi."""

    def __init__(self, problems: list[tuple[int, str | None, list[Issue]]]):
        self.problems = problems
        super().__init__(f"{len(problems)} ta rasm sifatsiz")


class DiagnosisService:
    def __init__(self, classifier: LeafClassifier):
        self.classifier = classifier

    def diagnose(self, images: list[UploadedImage]) -> DiagnosisResponse:
        # 1. Sifat — HAR BIR rasm tekshiriladi, xatolar birdaniga qaytariladi
        #    (foydalanuvchi 3 ta rasmni bittalab tuzatib, 3 marta yubormasligi uchun)
        problems = []
        for i, img in enumerate(images):
            report = check_quality(img.data)
            if not report.ok:
                problems.append((i, img.filename, report.issues))
        if problems:
            log.info("rad etildi: %s", [(i, [x.code.value for x in iss]) for i, _, iss in problems])
            raise ImageQualityError(problems)

        # 2. Model
        t0 = time.perf_counter()
        prediction = self.classifier.predict([load_image(img.data) for img in images])
        ms = (time.perf_counter() - t0) * 1000

        log.info("tashxis: model=%s top=%s p=%.3f review=%s rasmlar=%d %.0fms",
                 prediction.model_name, prediction.best.class_id, prediction.best.probability,
                 prediction.needs_review, len(images), ms)
        return self._to_response(prediction, len(images), ms)

    @staticmethod
    def _to_response(p: Prediction, n: int, ms: float) -> DiagnosisResponse:
        def score(s):
            return DiseaseScore(disease_id=s.class_id, name=disease_name(s.class_id),
                                probability=s.probability)

        return DiagnosisResponse(
            status=DiagnosisStatus.NEEDS_REVIEW if p.needs_review else DiagnosisStatus.DIAGNOSED,
            message=MSG_REVIEW if p.needs_review else MSG_DIAGNOSED,
            top=[score(s) for s in p.top],
            per_image=[score(s) for s in p.per_image],
            review_reasons=[r.value for r in p.review_reasons],
            model=p.model_name,
            images_count=n,
            inference_ms=round(ms, 1),
        )
