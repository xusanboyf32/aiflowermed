"""
API javobini mijoz tanlagan yozuvga o'tkazish: lotin (latn) yoki kirill (cyrl).

Bazada va kartochkalarda hamma matn LOTINDA saqlanadi. Kirill so'ralsa, javob
mijozga ketishidan oldin shu yerda o'giriladi. Shuning uchun:
    - har bir matnni ikki marta yozish shart emas,
    - API'ning qolgan qismi (servis, baza) yozuv haqida hech narsa bilmaydi.

O'zgarmaydigan maydonlar (ikkala yozuvda ham bir xil):
    id'lar, name_latin, name_en, ta'sir qiluvchi moddalar, dori savdo nomlari, manbalar.
Matn ichida ular uchrasa ham (advice.text) — lotinda qoladi (keep ro'yxati orqali).
"""

from __future__ import annotations

from collections.abc import Callable
from enum import Enum

from app.domain.schemas import DiagnosisResponse, ErrorResponse
from app.i18n.translit import strip_marks, to_cyrillic
from app.knowledge.cards import DiseaseCard


class Script(str, Enum):
    LATN = "latn"
    CYRL = "cyrl"


Converter = Callable[[str | None], str | None]


def protected_terms(card: DiseaseCard | None) -> list[str]:
    """Kartochkadagi o'zgarmasligi kerak bo'lgan atamalar."""
    if card is None:
        return []
    terms = [card.name_latin, card.name_en]
    for t in card.treatment:
        terms += t.active_ingredients + t.product_examples
    terms += [d.product for d in card.doses]
    return [t for t in terms if t]


def converter(script: Script, keep: list[str] | None = None) -> Converter:
    if script == Script.CYRL:
        return lambda s: to_cyrillic(s, keep=keep or []) if s else s
    return lambda s: strip_marks(s) if s else s


def localize_card(card: DiseaseCard, c: Converter) -> DiseaseCard:
    return card.model_copy(update={
        "name_uz": c(card.name_uz),
        "kind": c(card.kind),
        "danger": c(card.danger),
        "summary": c(card.summary),
        "signs": [c(x) for x in card.signs],
        "check_yourself": [c(x) for x in card.check_yourself],
        "look_alikes": [x.model_copy(update={"name": c(x.name), "difference": c(x.difference)})
                        for x in card.look_alikes],
        "act_now": [c(x) for x in card.act_now],
        # active_ingredients va product_examples — tegilmaydi
        "treatment": [t.model_copy(update={"group": c(t.group), "note": c(t.note)}) for t in card.treatment],
        # dozalar: savdo nomi va manba tegilmaydi, qolgan matn — yozuvga o'giriladi
        "doses": [d.model_copy(update={k: c(getattr(d, k)) for k in (
            "active", "where", "target", "per_10l", "per_sotix", "water", "per_ha", "interval", "warning")})
            for d in card.doses],
        "prevention": [c(x) for x in card.prevention],
        "also_affects": [c(x) for x in card.also_affects],
        "more_photos_request": c(card.more_photos_request),
    })


def localize_response(resp: DiagnosisResponse, script: Script) -> DiagnosisResponse:
    c = converter(script, protected_terms(resp.advice.card if resp.advice else None))
    update: dict = {
        "message": c(resp.message),
        "top": [s.model_copy(update={"name": c(s.name)}) for s in resp.top],
        "per_image": [p.model_copy(update={"name": c(p.name),
                                           "agronomist_label_name": c(p.agronomist_label_name)})
                      for p in resp.per_image],
    }
    if a := resp.agronomist:
        nd = a.new_disease and a.new_disease.model_copy(update={
            "name": c(a.new_disease.name), "description": c(a.new_disease.description),
            "treatment": c(a.new_disease.treatment), "disclaimer": c(a.new_disease.disclaimer)})
        update["agronomist"] = a.model_copy(update={"label_name": c(a.label_name), "note": c(a.note),
                                                     "new_disease": nd})
    if adv := resp.advice:
        update["advice"] = adv.model_copy(update={"text": c(adv.text), "card": localize_card(adv.card, c)})
    return resp.model_copy(update=update)


def localize_error(body: ErrorResponse, script: Script) -> ErrorResponse:
    c = converter(script)
    return body.model_copy(update={
        "message": c(body.message),
        "images": [im.model_copy(update={"issues": [i.model_copy(update={"message": c(i.message)})
                                                    for i in im.issues]})
                   for im in body.images],
    })
