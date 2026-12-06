"""Lotin → kirill transliteratsiyasi."""

import pytest

from app.i18n.translit import strip_marks, to_cyrillic, to_latin


@pytest.mark.parametrize("latin,cyrillic", [
    # Oddiy harflar
    ("barg", "барг"),
    ("qizil xol", "қизил хол"),
    ("hosil", "ҳосил"),
    # Ikki harfli birikmalar
    ("shamol", "шамол"),
    ("choy", "чой"),
    ("o'simlik", "ўсимлик"),
    ("tog'", "тоғ"),
    ("bo'g'in", "бўғин"),
    ("yangi", "янги"),
    ("dunyo", "дунё"),
    ("yulduz", "юлдуз"),
    ("yer", "ер"),
    ("kimyoviy", "кимёвий"),
    ("ng: dehqonga", "нг: деҳқонга"),
    # "yo'" — bu "yo" emas, "y" + "o'"
    ("yo'q", "йўқ"),
    ("yo'l", "йўл"),
    ("yo'qligini", "йўқлигини"),
    # "e": so'z boshida va unlidan keyin — э, boshqa joyda — е
    ("ekin", "экин"),
    ("meva", "мева"),
    ("poeziya", "поэзия"),
    ("bir-ekin", "бир-экин"),
    # Tutuq belgisi
    ("ma'lumot", "маълумот"),
    ("sur'at", "суръат"),
    ("Is'hoq", "Исҳоқ"),
])
def test_rules(latin, cyrillic):
    assert to_cyrillic(latin) == cyrillic


@pytest.mark.parametrize("latin,cyrillic", [
    ("Shamol", "Шамол"),
    ("SHAMOL", "ШАМОЛ"),
    ("O'zbekiston", "Ўзбекистон"),
    ("G'alla", "Ғалла"),
    ("Yangi", "Янги"),
    ("Ekin", "Экин"),
    ("Fungitsidlar", "Фунгицидлар"),
])
def test_case_is_kept(latin, cyrillic):
    assert to_cyrillic(latin) == cyrillic


@pytest.mark.parametrize("latin", ["o‘simlik", "oʻsimlik", "o’simlik", "oʼsimlik"])
def test_all_apostrophe_kinds(latin):
    assert to_cyrillic(latin) == "ўсимлик"


@pytest.mark.parametrize("latin,cyrillic", [
    ("fungitsid", "фунгицид"),
    ("fungitsidlar", "фунгицидлар"),        # o'zak + qo'shimcha
    ("akaritsidlar", "акарицидлар"),
    ("insektitsidlarni", "инсектицидларни"),
    ("oomitset", "оомицет"),
    ("silkitsangiz", "силкитсангиз"),       # istisno EMAS: "ts" → "тс"
])
def test_exceptions(latin, cyrillic):
    assert to_cyrillic(latin) == cyrillic


def test_marked_text_stays_latin_and_marks_disappear():
    text = "Uni tamaki oqqanoti (`Bemisia tabaci`) tarqatadi."
    assert to_cyrillic(text) == "Уни тамаки оққаноти (Bemisia tabaci) тарқатади."


def test_keep_terms_stay_latin():
    text = "Mis saqlovchi preparat (masalan: Kocide, Ridomil Gold, mis gidroksidi)."
    keep = ["Ridomil Gold", "mis gidroksidi", "Kocide"]
    assert to_cyrillic(text, keep=keep) == \
        "Мис сақловчи препарат (масалан: Kocide, Ridomil Gold, mis gidroksidi)."


def test_keep_matches_whole_words_only():
    # "mis" — keep da, lekin "mismi" ichida emas → "mismi" o'giriladi
    assert to_cyrillic("mis va mismi", keep=["mis"]) == "mis ва мисми"


@pytest.mark.parametrize("word", ["TYLCV", "yellow", "Kocide", "curl"])
def test_foreign_words_stay_latin(word):
    assert to_cyrillic(word) == word


def test_numbers_emoji_punctuation_untouched():
    text = "🌿 Dog'lar 2–3 mm, 70% — \"tez\" tarqaladi!"
    assert to_cyrillic(text) == "🌿 Доғлар 2–3 мм, 70% — \"тез\" тарқалади!"


def test_quote_apostrophe_is_not_a_letter():
    assert to_cyrillic("'salom'") == "'салом'"


def test_empty():
    assert to_cyrillic("") == ""


def test_strip_marks_for_latin_answer():
    assert strip_marks("tamaki oqqanoti (`Bemisia tabaci`)") == "tamaki oqqanoti (Bemisia tabaci)"



@pytest.mark.parametrize("cyrillic,latin", [
    ("Фитофтороз", "fitoftoroz"),
    ("ўргимчак тўри", "o'rgimchak to'ri"),
    ("ғубор", "g'ubor"),
    ("шира", "shira"),
    ("қора доғлар", "qora dog'lar"),
    ("already latin", "already latin"),
])
def test_to_latin_for_search(cyrillic, latin):
    assert to_latin(cyrillic) == latin
