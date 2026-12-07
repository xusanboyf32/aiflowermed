"""
Savol nimani so'rayapti: dori (preparat nomlari) yoki dozani (qancha, qanday ishlatish).

Nega kerak: dozalar har javobga yopishtirilsa — hech kim o'qimaydi (ChatGPT ham shunday qilmaydi).
Endi tartib suhbatga o'xshaydi:
    rasm / "nima bo'ldi?"          → tashxis va kimyosiz choralar, dori nomi YO'Q
    "qaysi dori kerak?"           → AI kartochkadan preparat NOMLARINI aytadi, raqamsiz
    "Ridomilni qanday ishlataman?" → tizim faqat SHU preparatning rasmiy dozasini kartochka qilib ko'rsatadi

Hammasi lotin, kichik harfga o'girib tekshiriladi: "Ридомилни қанча солай?" ham tushuniladi.
"""

from __future__ import annotations

import re

from app.i18n.translit import to_latin
from app.knowledge.cards import DiseaseCard, Dose

# Savol davolash / dori haqida. "sep" — faqat fe'l: "septorioz" (kasallik nomi) davolash so'rovi emas.
TREATMENT = re.compile(
    r"davol|dori|preparat|\bsep(?!tor)|purk|ishlov|nima qil|kurash|"
    r"fungitsid|insektitsid|akaritsid|ximikat|kimyo|zahar")

# Savol DOZA / ishlatish tartibi haqida. Yalang'och "qancha" yo'q: "qancha vaqtda pishadi?" doza emas.
# "qande" — og'zaki yozuv ("qande foydalanaman"), dehqonlar ko'p shunday yozadi.
DOSES = re.compile(
    r"doza|dozir|me'?yor|gramm|millilitr|\bml\b|eritma|aralashtir|suyultir|nisbat|"
    r"qanchadan|qancha (?:sol|qo'?sh|ishlat|sep|purk|ber|kerak|suv)|"
    r"necha (?:g\b|gr|gramm|ml|litr|qoshiq|qopqoq|marta|kunda|kun\b)|"
    r"qand(?:ay|e|ey) (?:qilib )?(?:foydalan|ishlat|qo'?lla|sep|purk|erit|tayyorla)|"
    r"(?:ishlatish|qo'?llash|foydalanish) (?:tartib|usul|yo'?l)")

_APOSTROPHES = str.maketrans({c: "'" for c in "ʻʼ‘’`´"})


def normalize(question: str) -> str:
    return to_latin(question).translate(_APOSTROPHES)


def asks_treatment(question: str) -> bool:
    q = normalize(question)
    return bool(TREATMENT.search(q) or DOSES.search(q))


def asks_doses(question: str) -> bool:
    return bool(DOSES.search(normalize(question)))


def _name_patterns(product: str) -> list[re.Pattern[str]]:
    """
    "Kosayd Super (Kocide)" → ["kosayd", "kocide"]: birinchi so'z va qavs ichidagi nom.
    Qisqa nom ("Xom") faqat butun so'z yoki qo'shimcha bilan: "xom pomidor" (= pishmagan) preparat emas.
    """
    names = [product.split(" ")[0], *re.findall(r"\(([^)\d%]+)\)", product)]
    patterns = []
    for name in names:
        word = re.escape(normalize(name.split(" ")[0]))
        tail = r"\w*" if len(word) >= 4 else r"(?:ni|ga|dan|ning)?\b(?!\s+(?:pomidor|meva|hosil))"
        patterns.append(re.compile(rf"\b{word}{tail}"))
    return patterns


def pick_doses(card: DiseaseCard, question: str) -> list[Dose]:
    """
    Savolga kerakli QISMI: preparat nomlansa — faqat o'sha; "issiqxona"/"dala" desa — o'sha joy uchun.
    Dozasiz yozuv (faqat ogohlantirish, masalan Bravo) — faqat nomi bilan so'ralganda.
    """
    q = normalize(question)
    named = [d for d in card.doses if any(p.search(q) for p in _name_patterns(d.product))]
    if named:
        return named
    doses = [d for d in card.doses if d.per_10l or d.per_sotix]
    if "issiqxona" in q:
        doses = [d for d in doses if "issiqxona" in d.where] or doses
    elif re.search(r"\bdala|ochiq", q):
        doses = [d for d in doses if "ochiq dala" in d.where] or doses
    return doses
