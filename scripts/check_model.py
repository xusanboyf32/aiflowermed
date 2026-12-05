"""
Model haqiqatan kasallikni topadimi — ko'z bilan tekshirish.

Har bir kasallik papkasidan N ta rasm olinadi va SAYTDAGI aynan o'sha kod
(sifat tekshiruvi + LeafClassifier) orqali o'tkaziladi. Har rasm uchun:
haqiqiy kasallik → model nima dedi → ishonch.

    python scripts/check_model.py            # har kasallikdan 3 tadan
    python scripts/check_model.py --per-class 10
"""

import argparse
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ai.vision.classifier import LeafClassifier  # noqa: E402
from app.ai.vision.quality import check_quality, load_image  # noqa: E402
from app.domain.diseases import disease_name  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--passport", default="models/tomato_leaf_v1.json")
    p.add_argument("--images", default="ml/data/processed/tomato_leaf/test")
    p.add_argument("--per-class", type=int, default=3)
    p.add_argument("--seed", type=int, default=None, help="bir xil rasmlar uchun raqam bering")
    a = p.parse_args()

    clf = LeafClassifier(a.passport)
    rng = random.Random(a.seed)
    correct = total = rejected = 0

    for class_dir in sorted(Path(a.images).iterdir()):
        files = [f for f in class_dir.iterdir() if f.suffix.lower() in {".jpg", ".jpeg", ".png"}]
        print(f"\n▶ {disease_name(class_dir.name)}")
        for f in rng.sample(files, min(a.per_class, len(files))):
            data = f.read_bytes()
            quality = check_quality(data)
            if not quality.ok:
                rejected += 1
                print(f"   ⏭  sifat tekshiruvidan o'tmadi: {[i.code.value for i in quality.issues]}")
                continue
            best = clf.predict([load_image(data)]).best
            ok = best.class_id == class_dir.name
            total += 1
            correct += ok
            mark = "✅" if ok else "❌"
            print(f"   {mark} model: {disease_name(best.class_id):32s} {best.probability:5.0%}   ({f.name[:20]}...)")

    print(f"\n{'=' * 60}\nTo'g'ri: {correct} / {total}  ({correct / max(total, 1):.0%})"
          f"   |   sifatdan o'tmagan: {rejected}")


if __name__ == "__main__":
    main()
