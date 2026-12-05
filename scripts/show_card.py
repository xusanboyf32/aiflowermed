"""
Kartochka mijozga qanday ko'rinishini terminalda ko'rish.

    python scripts/show_card.py tomato_late_blight
    python scripts/show_card.py tomato_late_blight --cyrl   # kirillda
    python scripts/show_card.py --all          # hammasini tekshiradi (xato bormi)
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.i18n.localize import Script, converter, protected_terms  # noqa: E402
from app.knowledge.cards import load_cards, render_text  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("disease_id", nargs="?")
    p.add_argument("--dir", default="knowledge/diseases")
    p.add_argument("--all", action="store_true")
    p.add_argument("--cyrl", action="store_true", help="kirill yozuvida ko'rsatish")
    a = p.parse_args()

    cards = load_cards(a.dir)
    if a.all or not a.disease_id:
        for c in cards.values():
            print(f"{'✅' if c.approved else '📝'} {c.status:9s} {c.id:32s} {c.name_uz}")
        print(f"\nJami: {len(cards)} ta | tasdiqlangan: {sum(c.approved for c in cards.values())}")
        return
    if a.disease_id not in cards:
        raise SystemExit(f"Topilmadi: {a.disease_id}. Mavjudlar: {', '.join(cards)}")
    card = cards[a.disease_id]
    script = Script.CYRL if a.cyrl else Script.LATN
    # API bilan bir xil yo'l: lotinda `...` belgilari olinadi, kirillda matn o'giriladi
    print(converter(script, protected_terms(card))(render_text(card, probability=0.86)))


if __name__ == "__main__":
    main()
