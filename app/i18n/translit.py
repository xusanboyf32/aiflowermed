"""
Lotin → kirill (o'zbek tili). Mijoz "Кирилл" tugmasini bossa, javob matni shu yerdan o'tadi.

Nega harfni harfga almashtirish yetmaydi:
    ekin      → экин     (so'z boshidagi "e" — "э")
    meva      → мева     (o'rtadagi "e" — "е")
    ma'lumot  → маълумот (tutuq belgisi — "ъ")
    yo'q      → йўқ      ("yo" emas, "y" + "o'")
    fungitsid → фунгицид (istisno; lekin silkitsangiz → силкитсангиз)

O'ZGARMAYDIGAN qismlar (lotinda qoladi):
    1. `...` ichidagi matn — kartochka muallifi lotincha atamani shunday belgilaydi:
       "tamaki oqqanoti (`Bemisia tabaci`)". Belgi (`) javobda ko'rinmaydi.
    2. keep=[...] da berilgan so'zlar — dori savdo nomlari, ta'sir qiluvchi moddalar, ilmiy nom.
    3. O'zbek lotin alifbosida yo'q harfli so'zlar ("c" — "ch" dan tashqari, "w"):
       Kocide, TYLCV, yellow — bu chet so'z, demak o'zgartirilmaydi.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from app.i18n.exceptions import STEMS

# Klaviaturalardagi har xil apostroflar → bitta oddiy "'"
_APOSTROPHES = str.maketrans({c: "'" for c in "ʻʼ‘’´"})

_SINGLE = {
    "a": "а", "b": "б", "d": "д", "f": "ф", "g": "г", "h": "ҳ", "i": "и", "j": "ж",
    "k": "к", "l": "л", "m": "м", "n": "н", "o": "о", "p": "п", "q": "қ", "r": "р",
    "s": "с", "t": "т", "u": "у", "v": "в", "x": "х", "y": "й", "z": "з",
}
_PAIRS = {"o'": "ў", "g'": "ғ", "sh": "ш", "ch": "ч", "yo": "ё", "yu": "ю", "ya": "я", "ye": "е"}
_VOWELS = set("aeiou")

_WORD = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)*'?")
_FOREIGN = re.compile(r"c(?!h)|w")
_MARKED = r"`[^`]*`"
# Uzunrog'i birinchi: "mis gidroksidi" "mis" dan oldin tekshirilsin
_STEMS = sorted(STEMS.items(), key=lambda kv: -len(kv[0]))


def strip_marks(text: str) -> str:
    """Lotin javobi uchun: `...` belgilarini olib tashlaydi, matn o'zi qoladi."""
    return re.sub(_MARKED, lambda m: m.group()[1:-1], text)


def to_cyrillic(text: str, keep: Iterable[str] = ()) -> str:
    """Matnni kirillga o'giradi; `...` va keep dagi so'zlar o'zgarmaydi."""
    if not text:
        return text
    terms = sorted({t for t in keep if t}, key=len, reverse=True)
    patterns = [_MARKED] + [rf"(?<![A-Za-z]){re.escape(t)}(?![A-Za-z])" for t in terms]
    parts = re.split(f"({'|'.join(patterns)})", text)
    out = []
    for n, part in enumerate(parts):
        if n % 2:                                   # himoyalangan qism
            out.append(part[1:-1] if part.startswith("`") else part)
        else:
            out.append(_WORD.sub(lambda m: _word(m.group()), part.translate(_APOSTROPHES)))
    return "".join(out)


def _word(word: str) -> str:
    # So'z oxiridagi apostrof faqat o'/g' bo'lsa harfga tegishli, aks holda bu qo'shtirnoq
    if word.endswith("'") and word[-2].lower() not in "og":
        return _word(word[:-1]) + "'"
    low = word.lower()
    if _FOREIGN.search(low):
        return word

    out: list[str] = []
    i, prev_vowel = 0, False
    for stem, cyr in _STEMS:
        if low.startswith(stem):
            out.append(_case(word[:len(stem)], cyr))
            i, prev_vowel = len(stem), stem[-1] in _VOWELS
            break

    while i < len(low):
        two, three = low[i:i + 2], low[i:i + 3]
        if two in ("o'", "g'"):
            src, cyr = word[i:i + 2], _PAIRS[two]
        elif low[i] == "y" and low[i + 1:i + 3] == "o'":       # yo'q → й + ў
            src, cyr = word[i], "й"
        elif three == "s'h":                                    # Is'hoq → Исҳоқ
            src, cyr = word[i:i + 3], "сҳ"
        elif two in _PAIRS:
            src, cyr = word[i:i + 2], _PAIRS[two]
        elif low[i] == "e":
            src, cyr = word[i], "э" if i == 0 or prev_vowel else "е"
        elif low[i] == "'":                                     # tutuq belgisi
            src, cyr = word[i], "ъ"
        else:
            src, cyr = word[i], _SINGLE[low[i]]
        out.append(_case(src, cyr))
        prev_vowel = src.lower() in _VOWELS or src.lower() in ("o'", "yo", "yu", "ya", "ye")
        i += len(src)
    return "".join(out)


def _case(src: str, cyr: str) -> str:
    """Sh → Ш, SH → Ш, sh → ш. Fungitsid → Фунгицид."""
    letters = [c for c in src if c.isalpha()]
    if len(letters) > 1 and all(c.isupper() for c in letters):
        return cyr.upper()
    return cyr[:1].upper() + cyr[1:] if letters and letters[0].isupper() else cyr


# ───────────────────────── kirill → lotin (qidiruv uchun) ─────────────────────────

_CYR_TO_LAT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j", "з": "z", "и": "i",
    "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t",
    "у": "u", "ф": "f", "х": "x", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "'", "ы": "i", "ь": "",
    "э": "e", "ю": "yu", "я": "ya", "ў": "o'", "қ": "q", "ғ": "g'", "ҳ": "h",
}


def to_latin(text: str) -> str:
    """
    Kirill → lotin, KICHIK harflarda. Faqat qidiruv uchun (ko'rsatish uchun emas):
    foydalanuvchi "фитофтороз" deb yozsa ham "fitoftoroz" kartochkasi topilsin.
    """
    return "".join(_CYR_TO_LAT.get(ch, ch) for ch in text.lower())
