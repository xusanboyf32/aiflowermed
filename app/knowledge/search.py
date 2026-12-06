"""
Bilim bazasidan qidirish (RAG'ning "R" qismi — retrieval): savolga mos kasallik kartochkasini topish.

Usul: so'zlarni 3 harfli bo'laklarga bo'lib (trigram), TF-IDF va kosinus o'xshashlik.
    "barglarida" → bar, arg, rgl, gla, lar, ari, rid, ida
    "bargi"      → bar, arg, rgi
O'zbek tilida bitta so'z o'nlab qo'shimcha bilan keladi (barg, barglar, bargimning...) —
butun so'z bo'yicha qidiruv ularni har xil so'z deb biladi. Bo'laklar esa umumiy qismni topadi,
kichik imlo xatosiga ham chidamli. "lar", "ini" kabi hamma joyda uchraydigan bo'laklar
IDF tufayli deyarli vazn olmaydi.

Nega embedding (vektor qidiruv) emas — hozircha:
    10 ta kartochka uchun bu yetarli, tekin, internetsiz, har safar BIR XIL natija (test qilish oson).
    Kartochkalar yuzlab bo'lganda — embedding'ga o'tiladi (interfeys o'zgarmaydi: search(query) → kartochkalar).
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

from app.i18n.translit import to_latin
from app.knowledge.cards import DiseaseCard

# Ma'no bermaydigan so'zlar — qidiruvni chalg'itmasin
STOPWORDS = {
    "va", "bu", "shu", "u", "men", "mening", "meni", "biz", "siz", "sizning", "nima", "nimaga", "nega", "qanday",
    "qanaqa", "qaysi", "qachon", "qayerda", "bilan", "uchun", "ham", "yoki", "lekin", "ammo", "agar", "bor", "yo'q",
    "edi", "ekan", "kerak", "mumkin", "bo'ldi", "bo'lyapti", "qilay", "qilsam", "qilish", "qiling", "kabi", "juda",
    "endi", "hozir", "yana", "keyin", "oldin", "salom", "assalomu", "alaykum", "rahmat", "iltimos", "unga",
    "pomidor", "pomidorim", "pomidorimning", "pomidorning",   # hamma kartochka pomidor haqida — farq qilmaydi
    # Harakat so'zlari kasallikni aniqlamaydi, faqat chalg'itadi: "SEPsa" ↔ "SEPtorioz" (baholashda topildi)
    "sep", "sepsa", "sepay", "sepaymi", "sepish", "sepdim", "sepiladi", "dori", "dorisi", "dorini", "preparat",
    "qarshi", "davolash", "davolasa", "bo'ladi", "yordam", "bering", "ayting", "kasallik", "kasalligi",
    "kasalligiga", "kasalligini",
}

# Maydonlar og'irligi: nom va belgilar — eng muhim; "o'xshash kasalliklar" ATAYLAB kiritilmagan
# (aks holda "fitoftoroz" so'zi alternarioz kartochkasini ham ko'tarib yuborardi).
FIELD_WEIGHTS = (("name", 3), ("kind", 1), ("summary", 1), ("signs", 2), ("check_yourself", 1),
                 ("also_affects", 1))


def words(text: str) -> list[str]:
    text = to_latin(text).translate(str.maketrans({c: "'" for c in "ʻʼ‘’`´"}))
    return [w.strip("'") for w in re.findall(r"[a-z']+", text) if w.strip("'") not in STOPWORDS]


def trigrams(text: str) -> Counter:
    grams: Counter = Counter()
    for w in words(text):
        w = w.replace("'", "")
        if len(w) < 3:
            continue
        padded = f"_{w}_"                           # so'z boshi/oxiri ham ma'lumot: "_fi", "oz_"
        grams.update(padded[i:i + 3] for i in range(len(padded) - 2))
    return grams


def card_text(card: DiseaseCard) -> list[tuple[str, int]]:
    fields = {
        "name": f"{card.name_uz} {card.name_latin}",
        "kind": card.kind,
        "summary": card.summary,
        "signs": " ".join(card.signs),
        "check_yourself": " ".join(card.check_yourself),
        "also_affects": " ".join(card.also_affects),
    }
    return [(fields[name], weight) for name, weight in FIELD_WEIGHTS]


@dataclass(frozen=True)
class Hit:
    card: DiseaseCard
    score: float


# Chat qidiruvida ishtirok etmaydi: "Sog'lom barg" kartochkasi matnida "dog'", "sarg'ayish" kabi so'zlar
# bor ("agar dog' paydo bo'lsa...") — kasallik haqidagi savollarga xato mos kelardi (baholashda topildi).
# U tashxis sahifasi uchun (model "sog'lom" desa).
EXCLUDED_FROM_CHAT = {"tomato_healthy"}


class CardSearch:
    def __init__(self, cards: list[DiseaseCard]):
        cards = [c for c in cards if c.id not in EXCLUDED_FROM_CHAT]
        self.cards = cards
        raw = []
        for card in cards:
            grams: Counter = Counter()
            for text, weight in card_text(card):
                for g, n in trigrams(text).items():
                    grams[g] += n * weight
            raw.append(grams)
        df = Counter(g for grams in raw for g in grams)
        n = len(cards)
        self.idf = {g: math.log((1 + n) / (1 + c)) + 1 for g, c in df.items()}
        self.vectors = [self._weigh(grams) for grams in raw]

    def _weigh(self, grams: Counter) -> dict[str, float]:
        vec = {g: (1 + math.log(c)) * self.idf.get(g, 0.0) for g, c in grams.items() if g in self.idf}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {g: v / norm for g, v in vec.items()}

    def search(self, query: str, top_k: int = 2, min_score: float = 0.15, relative: float = 0.6) -> list[Hit]:
        """
        Eng mos kartochkalar (ko'pi bilan top_k). Juda zaif o'xshashlik (min_score dan past) — qaytarilmaydi.
        0.15 — baholash to'plamida tanlangan: umumiy savollar ≤ 0.12, eng zaif to'g'ri topilma 0.175.
        "pomidor qachon ekiladi" kabi umumiy savolga kasallik kartochkasini zo'rlab tiqmaymiz.
        relative — 2-kartochka 1-sining kamida 60% iga teng bo'lsa qo'shiladi (aniq bitta bo'lsa — bitta).
        """
        q = self._weigh(trigrams(query))
        if not q:
            return []
        scored = sorted(((sum(w * vec.get(g, 0.0) for g, w in q.items()), card)
                         for vec, card in zip(self.vectors, self.cards)), key=lambda x: -x[0])
        if not scored or scored[0][0] < min_score:
            return []
        best = scored[0][0]
        return [Hit(card, round(score, 3)) for score, card in scored[:top_k]
                if score >= min_score and score >= best * relative]
