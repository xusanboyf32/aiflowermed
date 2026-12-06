"""
RAG qidiruvi sifati — baholash to'plami (retrieval_cases.yaml) bo'yicha.

Bu oddiy "ishlaydimi" testi emas — SIFAT o'lchovi. Kimdir qidiruvni "yaxshilab" buzib qo'ysa
(yangi so'z, boshqa chegara) — natija pasayadi va CI qizil bo'ladi.
Hozirgi natija: 1-o'rin 16/17, 2 ta ichida 17/17, umumiy savolga noto'g'ri kartochka 0/4.
"""

from pathlib import Path

import pytest
import yaml

from app.knowledge.cards import load_cards
from app.knowledge.search import CardSearch

CASES = yaml.safe_load((Path(__file__).parent / "retrieval_cases.yaml").read_text(encoding="utf-8"))
DISEASE = [c for c in CASES if c["expect"]]
GENERAL = [c for c in CASES if not c["expect"]]


@pytest.fixture(scope="module")
def search() -> CardSearch:
    return CardSearch(list(load_cards("knowledge/diseases").values()))


def ids(search, q) -> list[str]:
    return [h.card.id for h in search.search(q)]


def test_top1_accuracy(search):
    top1 = sum(1 for c in DISEASE if ids(search, c["q"])[:1] and ids(search, c["q"])[0] in c["expect"])
    assert top1 / len(DISEASE) >= 0.9, f"1-o'rin: {top1}/{len(DISEASE)}"


@pytest.mark.parametrize("case", DISEASE, ids=lambda c: c["q"][:40])
def test_right_card_is_in_top2(search, case):
    """Noaniq savolda ham to'g'ri kartochka LLM'ga yetib borishi kerak (2 ta ichida)."""
    assert set(case["expect"]) & set(ids(search, case["q"]))


@pytest.mark.parametrize("case", GENERAL, ids=lambda c: c["q"][:40])
def test_general_question_gets_no_disease_card(search, case):
    """"Pomidor qachon ekiladi" ga kasallik kartochkasini tiqmaymiz — model chalg'iydi."""
    assert ids(search, case["q"]) == []


def test_healthy_card_is_not_used_in_chat(search):
    assert "tomato_healthy" not in [c.id for c in search.cards]
