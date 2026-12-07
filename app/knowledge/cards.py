"""
Kasallik kartochkalari — bilim bazasi.

Kartochkalar knowledge/diseases/*.yaml fayllarida turadi (git'da, PR orqali o'zgartiriladi).
Rasm modeli kasallik NOMINI topadi, tarif va davolash usuli esa shu yerdan olinadi.
Nega LLM o'zi yozmaydi: LLM dori nomi yoki dozani to'qib chiqarishi mumkin. Bu yerdagi
matnni esa agronom tekshirgan (status: approved). Bu "grounding" deyiladi.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, model_validator

DISCLAIMER = ("⚠️ Bu ma'lumot tavsiya xarakterida. Preparat va dozani agro-do'kondagi mutaxassis "
              "bilan maslahatlashib qo'llang. Preparat yorlig'idagi ko'rsatmaga amal qiling.")

DOSES_TITLE = "💉 Dozalar (rasmiy yorliq bo'yicha):"
DOSES_NOTE = ("ℹ️ Me'yorlar Rossiya va Polsha davlat ro'yxatidagi rasmiy yorliqlardan olingan. Sotib olgan "
              "qadog'ingiz yorlig'idagi raqam boshqacha bo'lsa — o'z qadog'ingiz yorlig'iga amal qiling. "
              "Qo'lqop va niqob taqing, shamolsiz paytda — ertalab yoki kechqurun seping.")


class LookAlike(BaseModel):
    name: str
    difference: str


class TreatmentItem(BaseModel):
    group: str | None = None
    active_ingredients: list[str] = []
    product_examples: list[str] = []          # savdo nomlari — faqat misol, agro-do'konda tekshiriladi
    note: str | None = None


class Dose(BaseModel):
    """
    Bitta preparatning rasmiy me'yori (davlat ro'yxatidagi yorliqdan, manba havolasi bilan).
    Mijozga va chatga SO'ZMA-SO'Z ko'rsatiladi — LLM bu raqamlarni qayta yozmaydi.
    "1 sotix" = 100 m² (gektar me'yori / 100 — aniq hisob, taxmin emas).
    """
    product: str                               # savdo nomi, yorliqdagidek
    active: str                                # ta'sir etuvchi modda
    where: Literal["ochiq dala", "issiqxona", "ochiq dala va issiqxona"]
    target: str                                # rasmiy ro'yxatda nimaga qarshi ruxsat etilgan
    per_10l: str | None = None                 # 10 litr suvga (konsentratsiya)
    per_sotix: str | None = None               # 1 sotix (100 m²) ga
    water: str | None = None                   # 1 sotixga sarflanadigan eritma
    per_ha: str | None = None                  # gektariga (rasmiy me'yor)
    interval: str | None = None                # ishlovlar orasidagi kun
    max_treatments: int | None = Field(default=None, ge=1)
    waiting_days: int | None = Field(default=None, ge=0)   # oxirgi ishlovdan hosil yig'ishgacha
    warning: str | None = None
    source: str = Field(pattern=r"^https://")

    @model_validator(mode="after")
    def _has_dose_or_warning(self) -> "Dose":
        if not (self.per_10l or self.per_sotix or self.warning):
            raise ValueError(f"{self.product}: doza (per_10l/per_sotix) yoki ogohlantirish bo'lishi shart")
        return self


def dose_text(d: Dose) -> str:
    """Bitta doza → bir qator matn (sayt, Telegram, chat — hammasida bir xil)."""
    head = f"• {d.product} ({d.active}) — {d.target} uchun, {d.where}"
    amounts = []
    if d.per_10l:
        amounts.append(f"10 litr suvga {d.per_10l}")
    if d.per_sotix:
        amounts.append(f"1 sotixga (100 m²) {d.per_sotix}" + (f", {d.water} eritma" if d.water else ""))
    elif d.water:
        amounts.append(f"1 sotixga (100 m²) {d.water} eritma")
    parts = [head + (": " + "; ".join(amounts) if amounts else "")]
    if d.per_ha:
        parts[-1] += f" (gektariga {d.per_ha})"
    if d.interval:
        parts.append(f"Takrorlash: {d.interval}")
    if d.max_treatments:
        parts.append(f"Mavsumda ko'pi bilan {d.max_treatments} marta")
    if d.waiting_days is not None:
        parts.append(f"Oxirgi ishlovdan keyin hosilni {d.waiting_days} kundan oldin yig'mang")
    elif amounts:
        parts.append("Kutish muddatini (hosil yig'ishgacha) qadoq yorlig'idan o'qing")
    text = ". ".join(parts) + "."
    if d.warning:
        text += f" ⚠️ {d.warning}"
    return text


def doses_block(card: "DiseaseCard") -> str | None:
    """Kartochkadagi hamma dozalar — sarlavha va eslatma bilan. Dozasi yo'q bo'lsa — None."""
    if not card.doses:
        return None
    return "\n".join([DOSES_TITLE, *[dose_text(d) for d in card.doses], DOSES_NOTE])


class DiseaseCard(BaseModel):
    id: str
    status: Literal["draft", "approved"]
    name_uz: str = Field(min_length=2)
    name_latin: str = ""
    name_en: str = ""
    kind: str
    danger: str
    summary: str = Field(min_length=20)
    signs: list[str] = Field(min_length=1)
    check_yourself: list[str] = Field(min_length=1)
    look_alikes: list[LookAlike] = []
    act_now: list[str] = Field(min_length=1)
    treatment: list[TreatmentItem] = []
    doses: list[Dose] = []
    prevention: list[str] = []
    also_affects: list[str] = []
    more_photos_request: str = ""
    sources: list[str] = []

    @property
    def approved(self) -> bool:
        return self.status == "approved"


def load_cards(directory: str | Path) -> dict[str, DiseaseCard]:
    """Papkadagi hamma kartochkani o'qiydi. Xato bo'lsa — darhol to'xtaydi (fayl nomi bilan)."""
    cards: dict[str, DiseaseCard] = {}
    for path in sorted(Path(directory).glob("*.yaml")):
        try:
            card = DiseaseCard.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
        except Exception as e:
            raise ValueError(f"Kartochkada xato: {path.name}\n{e}") from e
        if card.id != path.stem:
            raise ValueError(f"{path.name}: fayl nomi va id mos emas ({card.id})")
        cards[card.id] = card
    return cards


def render_text(card: DiseaseCard, probability: float | None = None, by_agronomist: bool = False,
                agronomist_note: str | None = None) -> str:
    """Kartochkadan mijozga o'qish uchun to'liq matn (Telegram, chat, sayt uchun)."""
    lines: list[str] = []
    if card.id.endswith("_healthy"):
        lines.append("✅ Rasmga qaraganda barg sog'lom ko'rinadi.")
    elif by_agronomist:
        lines.append(f"🌿 Agronom xulosasi: {card.name_uz}.")
    else:
        sure = f" (ishonch {probability:.0%})" if probability is not None else ""
        lines.append(f"🌿 Rasmga qaraganda bu {card.name_uz} bo'lishi ehtimoli katta{sure}.")
    if card.name_latin:
        lines[-1] += f" Ilmiy nomi: {card.name_latin}."
    lines += ["", card.summary]

    if agronomist_note:
        lines += ["", "👨‍🌾 Agronom izohi:", agronomist_note]

    def section(title: str, items: list[str]):
        if items:
            lines.extend(["", title, *[f"• {x}" for x in items]])

    section("🔎 Nega shunday deb o'ylaymiz:", card.signs)
    section("🧐 Aniq bilish uchun o'zingiz tekshiring:", card.check_yourself)
    section("↔️ O'xshash kasalliklardan farqi:", [f"{x.name}: {x.difference}" for x in card.look_alikes])

    if card.act_now:
        lines += ["", "🚑 Hozir nima qilish kerak:"]
        lines += [f"{i}. {step}" for i, step in enumerate(card.act_now, 1)]

    if card.treatment:
        lines += ["", "💊 Preparatlar:"]
        for t in card.treatment:
            if t.group:
                lines.append(f"• {t.group}: {', '.join(t.active_ingredients)}"
                             + (f" (masalan: {', '.join(t.product_examples)})" if t.product_examples else ""))
            if t.note:
                lines.append(f"  ℹ️ {t.note}")

    if block := doses_block(card):
        lines += ["", block]

    section("🛡 Oldini olish:", card.prevention)
    if card.also_affects:
        lines += ["", f"🌱 Bu kasallik yana quyidagilarga ham yuqadi: {', '.join(card.also_affects)}."]
    if card.more_photos_request:
        lines += ["", f"📷 {card.more_photos_request}"]
    if card.treatment:
        lines += ["", DISCLAIMER]
    return "\n".join(lines)


class KnowledgeBase:
    """
    Hamma kartochkalar bir joyda. Ilova ishga tushganda BIR MARTA yuklanadi.

    Xavfsizlik qoidasi: mijozga faqat agronom tasdiqlagan (approved) kartochka ko'rsatiladi.
    show_drafts=True faqat o'z kompyuteringizda sinab ko'rish uchun (.env: AIFM_SHOW_DRAFT_CARDS=true).
    """

    def __init__(self, cards: dict[str, DiseaseCard], show_drafts: bool = False):
        self.cards = cards
        self.show_drafts = show_drafts

    @classmethod
    def load(cls, directory: str | Path, show_drafts: bool = False) -> "KnowledgeBase":
        return cls(load_cards(directory), show_drafts)

    def get(self, disease_id: str | None) -> DiseaseCard | None:
        card = self.cards.get(disease_id or "")
        if card is None or (not card.approved and not self.show_drafts):
            return None
        return card

    def visible(self) -> list[DiseaseCard]:
        """Mijozga ko'rsatsa bo'ladigan kartochkalar (tasdiqlangan; lokal sinovda — qoralamalar ham)."""
        return [c for c in self.cards.values() if c.approved or self.show_drafts]

    def missing(self, class_ids: list[str]) -> list[str]:
        """Model biladigan, lekin kartochkasi yo'q toifalar (ishga tushishda tekshiriladi)."""
        return [c for c in class_ids if c not in self.cards]
