"""
PlantVillage pomidor rasmlarini train / val / test qismlarga bo'ladi.

Natija:
    ml/data/processed/tomato_leaf/
        train/<toifa>/*.jpg   — model shu rasmlardan o'rganadi        (70%)
        val/<toifa>/*.jpg     — o'qitish paytida tekshirish uchun      (15%)
        test/<toifa>/*.jpg    — eng oxirida bir marta baholash uchun   (15%)
        classes.json          — toifalar ro'yxati (tartibi muhim!)
        summary.json          — har bir qismda nechta rasm borligi

Ishga tushirish (loyiha ildizidan):
    python ml/data/prepare_dataset.py
"""

import argparse
import json
import random
import shutil
from collections import Counter
from pathlib import Path

# PlantVillage papka nomi → bizning toifa ID'imiz.
# ID'lar keyin bilimlar bazasidagi (knowledge/diseases) kartochkalar bilan bog'lanadi.
CLASS_MAP = {
    "Tomato___Bacterial_spot": "tomato_bacterial_spot",
    "Tomato___Early_blight": "tomato_early_blight",
    "Tomato___Late_blight": "tomato_late_blight",
    "Tomato___Leaf_Mold": "tomato_leaf_mold",
    "Tomato___Septoria_leaf_spot": "tomato_septoria_leaf_spot",
    "Tomato___Spider_mites Two-spotted_spider_mite": "tomato_spider_mites",
    "Tomato___Target_Spot": "tomato_target_spot",
    "Tomato___Tomato_Yellow_Leaf_Curl_Virus": "tomato_yellow_leaf_curl_virus",
    "Tomato___Tomato_mosaic_virus": "tomato_mosaic_virus",
    "Tomato___healthy": "tomato_healthy",
}

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png"}


def split_files(files: list[Path], val_ratio: float, test_ratio: float, seed: int):
    """Fayllarni aralashtirib, uch qismga bo'ladi. Seed bir xil bo'lsa — natija ham har doim bir xil."""
    files = sorted(files)                 # OS qanday tartibda bersa ham, bir xil boshlang'ich holat
    random.Random(seed).shuffle(files)

    n_test = round(len(files) * test_ratio)
    n_val = round(len(files) * val_ratio)

    test = files[:n_test]
    val = files[n_test:n_test + n_val]
    train = files[n_test + n_val:]
    return {"train": train, "val": val, "test": test}


def prepare_dataset(
    source: Path,
    output: Path,
    val_ratio: float = 0.15,
    test_ratio: float = 0.15,
    seed: int = 42,
) -> dict[str, dict[str, int]]:
    """Asosiy ish shu yerda. main() dan alohida — shuning uchun testlarda to'g'ridan-to'g'ri chaqiriladi."""
    if not source.exists():
        raise SystemExit(f"Manba topilmadi: {source}\nAvval PlantVillage'ni yuklab oling.")

    if output.exists():
        shutil.rmtree(output)             # har safar toza holatdan boshlaymiz

    summary: dict[str, Counter] = {"train": Counter(), "val": Counter(), "test": Counter()}

    for folder_name, class_id in CLASS_MAP.items():
        class_dir = source / folder_name
        if not class_dir.is_dir():
            raise SystemExit(f"Toifa papkasi topilmadi: {class_dir}")
        files = [p for p in class_dir.iterdir() if p.suffix.lower() in IMAGE_EXTENSIONS]
        if not files:
            raise SystemExit(f"Bo'sh yoki topilmadi: {class_dir}")

        for split_name, split_files_ in split_files(files, val_ratio, test_ratio, seed).items():
            target_dir = output / split_name / class_id
            target_dir.mkdir(parents=True, exist_ok=True)
            for f in split_files_:
                shutil.copy2(f, target_dir / f.name)
            summary[split_name][class_id] = len(split_files_)

        print(f"{class_id:35s} {len(files):5d} ta rasm")

    classes = sorted(CLASS_MAP.values())
    (output / "classes.json").write_text(json.dumps(classes, indent=2), encoding="utf-8")
    result = {k: dict(v) for k, v in summary.items()}
    (output / "summary.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default="ml/data/raw/plantvillage/raw/color")
    parser.add_argument("--output", default="ml/data/processed/tomato_leaf")
    parser.add_argument("--val-ratio", type=float, default=0.15)
    parser.add_argument("--test-ratio", type=float, default=0.15)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args(argv)

    output = Path(args.output)
    summary = prepare_dataset(
        Path(args.source), output, args.val_ratio, args.test_ratio, args.seed
    )

    print("-" * 45)
    for split_name, counts in summary.items():
        print(f"{split_name:6s} {sum(counts.values()):6d} ta rasm")
    print(f"\nTayyor: {output}")


if __name__ == "__main__":
    main()
