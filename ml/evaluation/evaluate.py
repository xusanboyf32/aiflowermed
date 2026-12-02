"""
Yakuniy imtihon: o'qitilgan modelni hech qachon ko'rmagan rasmlarda baholaydi.

    python -m ml.evaluation.evaluate --run-dir ml/runs/tomato_leaf_v1 --split test

Natija (run papkasiga yoziladi):
    test_report.json  — accuracy, macro F1, har bir toifa, confusion matrix
    test_errors.json  — model adashgan HAR BIR rasm: fayl, haqiqiy javob, model javobi, ishonch

⚠️ test to'plami — "bir martalik imtihon". Natijaga qarab modelni qayta-qayta sozlasangiz,
   test ham "ko'rilgan" bo'lib qoladi va endi halol baho bermaydi. Sozlash — val bilan.
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

import torch
from torch.utils.data import DataLoader
from torchvision import datasets

from ml.training.metrics import summarize
from ml.training.model_io import eval_transform, load_checkpoint

log = logging.getLogger("evaluate")


@torch.no_grad()
def predict(model, loader, device):
    """Har bir rasm uchun: eng ehtimoliy toifa va uning ehtimoli (0..1)."""
    preds, confs, targets = [], [], []
    for images, labels in loader:
        probs = torch.softmax(model(images.to(device)), dim=1)
        conf, pred = probs.max(dim=1)
        preds += pred.tolist()
        confs += conf.tolist()
        targets += labels.tolist()
    return targets, preds, confs


def evaluate(run_dir: Path, data_dir: Path, split: str = "test",
             batch_size: int = 64, workers: int = 0, device: str = "cpu") -> dict:
    model, classes, image_size, _ = load_checkpoint(run_dir / "best.pt", device)

    ds = datasets.ImageFolder(data_dir / split, transform=eval_transform(image_size))
    if ds.classes != classes:
        raise SystemExit(f"Toifalar mos emas!\nmodel: {classes}\n{split}: {ds.classes}")

    loader = DataLoader(ds, batch_size=batch_size, shuffle=False, num_workers=workers)
    log.info("%s: %d ta rasm baholanmoqda (device=%s)...", split, len(ds), device)
    y_true, y_pred, confs = predict(model, loader, device)

    report = summarize(y_true, y_pred, classes)
    report["split"] = split
    report["num_images"] = len(ds)

    errors = [
        {
            "file": str(Path(ds.samples[i][0]).relative_to(data_dir)),
            "true": classes[t],
            "predicted": classes[p],
            "confidence": round(c, 4),
        }
        for i, (t, p, c) in enumerate(zip(y_true, y_pred, confs))
        if t != p
    ]
    errors.sort(key=lambda e: -e["confidence"])       # eng xavflisi tepada: ishonch bilan adashgani

    (run_dir / f"{split}_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (run_dir / f"{split}_errors.json").write_text(json.dumps(errors, indent=2, ensure_ascii=False),
                                                  encoding="utf-8")

    log.info("accuracy = %.4f | macro F1 = %.4f | xatolar = %d / %d",
             report["accuracy"], report["macro_f1"], len(errors), len(ds))
    for e in errors[:10]:
        log.info("  ✗ %-30s → %-30s (ishonch %.0f%%)", e["true"], e["predicted"], e["confidence"] * 100)
    return report


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(message)s",
                        datefmt="%H:%M:%S")
    p = argparse.ArgumentParser()
    p.add_argument("--run-dir", required=True)
    p.add_argument("--data-dir", default="ml/data/processed/tomato_leaf")
    p.add_argument("--split", default="test", choices=["train", "val", "test"])
    p.add_argument("--batch-size", type=int, default=64)
    p.add_argument("--workers", type=int, default=0)
    p.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    a = p.parse_args(argv)
    evaluate(Path(a.run_dir), Path(a.data_dir), a.split, a.batch_size, a.workers, a.device)


if __name__ == "__main__":
    main()
