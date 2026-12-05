"""
Agronom javobining qoralamasi — "hozir qaysi qadamdamiz" (holat mashinasi).

Telegram'ga bog'liq emas: bot har bir tugma/xabarda shu obyektning metodini chaqiradi,
keyin `draft.step` ga qarab keyingi savolni ko'rsatadi. Shuning uchun butun oqimni
botsiz, oddiy unit testlar bilan tekshirish mumkin.

Oqim:
    CHOOSE ─[✅ AI to'g'ri]──────────────────────────────┐
       └──[✏️ Boshqa tashxis]→ LABEL (har bir rasm) ─────┤
                                                         ▼
               🆕 bor → NEW_NAME → NEW_DESCRIPTION → NEW_TREATMENT → CONFIRM
               hammasi 🚫 → CONFIRM
               qolgani → NOTE (ixtiyoriy) → CONFIRM → [Yuborish] / [Qaytadan]
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum

from app.bot.review_flow import (
    MAX_NOTE_LENGTH,
    MIN_DESCRIPTION_LENGTH,
    MIN_NAME_LENGTH,
    MIN_TREATMENT_LENGTH,
)
from app.domain.labels import NOT_TOMATO_LEAF, UNKNOWN_DISEASE
from app.domain.review import NewDiseaseInput, ReviewInput


class Step(str, Enum):
    CHOOSE = "choose"                    # [✅ AI to'g'ri] yoki [✏️ Boshqa tashxis]
    LABEL = "label"                      # rasm uchun belgi tanlash
    NEW_NAME = "new_name"
    NEW_DESCRIPTION = "new_description"
    NEW_TREATMENT = "new_treatment"
    NOTE = "note"                        # qisqa izoh yoki ⏭
    CONFIRM = "confirm"                  # xulosa → Yuborish / Qaytadan


TEXT_STEPS = {Step.NEW_NAME, Step.NEW_DESCRIPTION, Step.NEW_TREATMENT, Step.NOTE}


class DraftError(Exception):
    """Agronomga ko'rsatiladigan tushunarli xato (masalan, matn juda qisqa)."""


@dataclass
class ReviewDraft:
    diagnosis_id: str
    model_labels: list[str]
    labels: list[str] = field(default_factory=list)
    note: str | None = None
    new_name: str | None = None
    new_description: str | None = None
    new_treatment: str | None = None
    step: Step = Step.CHOOSE

    # ───────────── holat ─────────────

    @property
    def image_count(self) -> int:
        return len(self.model_labels)

    @property
    def current_image(self) -> int:
        """Hozir qaysi rasm uchun belgi so'ralyapti (0 dan)."""
        return len(self.labels)

    # ───────────── harakatlar ─────────────

    def accept_ai(self) -> None:
        """Model har bir rasmda to'g'ri topgan — bitta bosish bilan tasdiqlash."""
        self._require(Step.CHOOSE)
        self.labels = list(self.model_labels)
        self._after_labels()

    def start_manual(self) -> None:
        """[✏️ Boshqa tashxis] yoki [Qaytadan] — belgilarni boshidan qo'yish."""
        self.labels, self.note = [], None
        self.new_name = self.new_description = self.new_treatment = None
        self.step = Step.LABEL

    def choose(self, label: str) -> None:
        self._require(Step.LABEL)
        self.labels.append(label)
        if len(self.labels) == self.image_count:
            self._after_labels()

    def choose_rest(self) -> None:
        """[⬇️ Qolganlari ham shu] — oxirgi tanlangan belgini qolgan rasmlarga ham qo'yadi."""
        self._require(Step.LABEL)
        if not self.labels:
            raise DraftError("Avval birinchi rasm uchun belgi tanlang.")
        self.labels += [self.labels[-1]] * (self.image_count - len(self.labels))
        self._after_labels()

    def set_text(self, text: str) -> None:
        """Agronom matn yozdi — qaysi maydonga tushishi `step` ga bog'liq."""
        text = (text or "").strip()
        if self.step == Step.NEW_NAME:
            self._min(text, MIN_NAME_LENGTH, "Kasallik nomi")
            self.new_name, self.step = text, Step.NEW_DESCRIPTION
        elif self.step == Step.NEW_DESCRIPTION:
            self._min(text, MIN_DESCRIPTION_LENGTH, "Tarif")
            self.new_description, self.step = text, Step.NEW_TREATMENT
        elif self.step == Step.NEW_TREATMENT:
            self._min(text, MIN_TREATMENT_LENGTH, "Davolash usuli")
            self.new_treatment, self.step = text, Step.CONFIRM
        elif self.step == Step.NOTE:
            if len(text) > MAX_NOTE_LENGTH:
                raise DraftError(f"Izoh juda uzun ({len(text)} belgi, ko'pi bilan {MAX_NOTE_LENGTH}). "
                                 "Faqat shu rasmga xos gapni yozing — umumiy ma'lumotni kartochka beradi.")
            self.note, self.step = (text or None), Step.CONFIRM
        else:
            raise DraftError("Hozir matn kutilmayapti — tugmalardan foydalaning.")

    def skip_note(self) -> None:
        self._require(Step.NOTE)
        self.note, self.step = None, Step.CONFIRM

    def to_review(self, reviewer_id: int | None) -> ReviewInput:
        self._require(Step.CONFIRM)
        new_disease = None
        if UNKNOWN_DISEASE in self.labels:
            new_disease = NewDiseaseInput(self.new_name or "", self.new_description or "",
                                          self.new_treatment or "")
        return ReviewInput(image_labels=list(self.labels), note=self.note,
                           new_disease=new_disease, reviewer_id=reviewer_id)

    # ───────────── FSM xotirasi uchun (dict ↔ obyekt) ─────────────

    def to_dict(self) -> dict:
        return {**asdict(self), "step": self.step.value}

    @classmethod
    def from_dict(cls, data: dict) -> ReviewDraft:
        return cls(**{**data, "step": Step(data["step"])})

    # ───────────── ichki ─────────────

    def _after_labels(self) -> None:
        if UNKNOWN_DISEASE in self.labels:
            self.step = Step.NEW_NAME               # yangi kasallik: tarif shu yerda yoziladi
        elif all(label == NOT_TOMATO_LEAF for label in self.labels):
            self.step = Step.CONFIRM                # barg emas: izoh shart emas, mijozga tayyor xabar
        else:
            self.step = Step.NOTE

    def _require(self, step: Step) -> None:
        if self.step != step:
            raise DraftError("Bu tugma eskirgan — oxirgi xabardagi tugmalardan foydalaning.")

    @staticmethod
    def _min(text: str, n: int, what: str) -> None:
        if len(text) < n:
            raise DraftError(f"{what} juda qisqa (kamida {n} belgi). Qayta yozing.")
