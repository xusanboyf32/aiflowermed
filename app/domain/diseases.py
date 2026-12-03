"""
Kasalliklarning o'zbekcha nomlari.

Vaqtinchalik: keyingi bosqichda bu ma'lumotlar bilimlar bazasiga (knowledge/diseases,
agronom tasdiqlagan kartochkalar) ko'chadi. Hozircha javobda ID emas, tushunarli nom chiqishi uchun.
"""

DISEASE_NAMES_UZ: dict[str, str] = {
    "tomato_bacterial_spot": "Bakterial dog'lanish",
    "tomato_early_blight": "Alternarioz (erta fitoftoroz)",
    "tomato_late_blight": "Fitoftoroz (kech fitoftoroz)",
    "tomato_leaf_mold": "Barg mog'ori (kladosporioz)",
    "tomato_septoria_leaf_spot": "Septorioz",
    "tomato_spider_mites": "O'rgimchakkana",
    "tomato_target_spot": "Nishonsimon dog'lanish",
    "tomato_yellow_leaf_curl_virus": "Sariq barg burishish virusi",
    "tomato_mosaic_virus": "Mozaika virusi",
    "tomato_healthy": "Sog'lom barg",
}


def disease_name(disease_id: str) -> str:
    return DISEASE_NAMES_UZ.get(disease_id, disease_id)
