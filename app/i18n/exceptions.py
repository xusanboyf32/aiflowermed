"""
Qoida bilan to'g'ri o'girib bo'lmaydigan so'zlar — asosan rus tilidan kirganlar ("ts" → "ц").

Kalit — so'zning O'ZAGI, kichik harfda. Qo'shimchalar odatdagi qoida bilan qo'shiladi:
    fungitsidlar → фунгицид + лар → фунгицидлар

Nega hamma "ts" ni "ц" qilmaymiz?
    silkitsangiz → силкитсангиз (bu yerda "ц" xato bo'lardi: silkit + sangiz)

Yangi so'z qo'shsangiz — tests/unit/app/test_translit.py ga ham misol qo'shing.
"""

STEMS: dict[str, str] = {
    "akaritsid": "акарицид",
    "fungitsid": "фунгицид",
    "gerbitsid": "гербицид",
    "insektitsid": "инсектицид",
    "oomitset": "оомицет",
}
