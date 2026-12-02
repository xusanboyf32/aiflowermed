"""
Pomidor bargi kasalliklarini aniqlovchi modelni o'qitadi (transfer learning).

Natija:  ml/runs/<run_name>/
    best.pt         — eng yaxshi epoch'dagi og'irliklar (val macro F1 bo'yicha)
    config.json     — qaysi sozlamalar bilan o'qitilgani
    classes.json    — toifalar tartibi (model chiqishidagi raqam → kasallik)
    metrics.json    — har epoch natijalari
    train.log       — to'liq log

Ishga tushirish:
    # Kompyuterda kichik tekshiruv (1-2 daqiqa, kod ishlayaptimi?)
    python -m ml.training.train --limit-per-class 5 --epochs 1 --device cpu --workers 0

    # Colab'da to'liq o'qitish (GPU)
    python -m ml.training.train --epochs 10
"""

from __future__ import annotations

import argparse
import json
import logging
import random
import time
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import timm
import torch
from torch import nn
from torch.utils.data import DataLoader, Subset
from torchvision import datasets, transforms

from ml.training.metrics import summarize

log = logging.getLogger("train")

# ImageNet statistikasi — model aynan shunday normallashtirilgan rasmlarda oldindan o'qitilgan.
# Backend'da inference qilganda ham AYNAN shu qiymatlar ishlatilishi shart.
IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)


@dataclass
class Config:
    data_dir: str = "ml/data/processed/tomato_leaf"
    output_dir: str = "ml/runs"
    run_name: str = ""
    model_name: str = "efficientnet_b0"
    pretrained: bool = True
    image_size: int = 224
    epochs: int = 10
    batch_size: int = 32
    lr: float = 3e-4
    weight_decay: float = 1e-4
    label_smoothing: float = 0.1
    workers: int = 2
    device: str = "auto"
    seed: int = 42
    limit_per_class: int = 0          # 0 = hammasi; >0 = har toifadan N ta (tez tekshiruv uchun)


# ───────────────────────── yordamchilar ─────────────────────────

def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


def pick_device(name: str) -> torch.device:
    if name == "auto":
        return torch.device("cuda" if torch.cuda.is_available() else "cpu")
    return torch.device(name)


def setup_logging(run_dir: Path) -> None:
    fmt = logging.Formatter("%(asctime)s | %(levelname)-7s | %(message)s", "%H:%M:%S")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.handlers.clear()
    for handler in (logging.StreamHandler(), logging.FileHandler(run_dir / "train.log", encoding="utf-8")):
        handler.setFormatter(fmt)
        root.addHandler(handler)


# ───────────────────────── ma'lumot ─────────────────────────

def build_transforms(image_size: int):
    # AUGMENTATSIYA — faqat train uchun.
    # PlantVillage rasmlari laboratoriyada, bir xil fonda olingan. Dala rasmlari esa
    # har xil burchak, yorug'lik va masofada bo'ladi. Augmentatsiya model "ko'rgan"
    # rasmlarni dalaga yaqinlashtiradi va yodlab olishning (overfitting) oldini oladi.
    train_tf = transforms.Compose([
        transforms.RandomResizedCrop(image_size, scale=(0.6, 1.0)),     # yaqin/uzoqdan, qismini
        transforms.RandomHorizontalFlip(),
        transforms.RandomVerticalFlip(),
        transforms.RandomRotation(20),
        transforms.ColorJitter(brightness=0.3, contrast=0.3, saturation=0.2, hue=0.02),  # quyosh/soya
        transforms.RandomApply([transforms.GaussianBlur(3)], p=0.2),    # telefon kamerasi xiraligi
        transforms.ToTensor(),
        transforms.Normalize(IMAGENET_MEAN, IMAGENET_STD),
    ])
    # Val/test — o'zgarishsiz, har doim bir xil. Aks holda natijalarni solishtirib bo'lmaydi.
    eval_tf = transforms.Compose([
        transforms.Resize(int(image_size * 1.14)),
        transforms.CenterCrop(image_size),
        transforms.ToTensor(),
        transforms.Normalize(IMAGENET_MEAN, IMAGENET_STD),
    ])
    return train_tf, eval_tf


def limit_dataset(ds: datasets.ImageFolder, per_class: int) -> Subset:
    """Har toifadan faqat birinchi N ta rasmni oladi (tez tekshiruv uchun)."""
    taken: Counter = Counter()
    indices = []
    for i, (_, label) in enumerate(ds.samples):
        if taken[label] < per_class:
            indices.append(i)
            taken[label] += 1
    return Subset(ds, indices)


def labels_of(ds) -> list[int]:
    if isinstance(ds, Subset):
        return [ds.dataset.targets[i] for i in ds.indices]
    return list(ds.targets)


def class_weights(labels: list[int], num_classes: int) -> torch.Tensor:
    """
    CLASS IMBALANCE yechimi.
    Kam rasmli toifadagi xato loss'ga ko'proq "og'irlik" qo'shadi:
        weight = umumiy_rasmlar / (toifalar_soni * shu_toifadagi_rasmlar)
    Mozaika (373 ta) xatosi sariq burishish (5357 ta) xatosidan ~14 barobar "qimmatroq" bo'ladi.
    """
    counts = np.bincount(labels, minlength=num_classes).astype(float)
    counts[counts == 0] = 1.0
    weights = len(labels) / (num_classes * counts)
    return torch.tensor(weights, dtype=torch.float32)


def check_class_order(ds: datasets.ImageFolder, data_dir: Path) -> list[str]:
    """
    ImageFolder toifalarni papka nomi bo'yicha alifbo tartibida raqamlaydi.
    classes.json ham shu tartibda bo'lishi SHART — aks holda backend "3" ni boshqa kasallik deb o'qiydi.
    """
    expected = json.loads((data_dir / "classes.json").read_text(encoding="utf-8"))
    if ds.classes != expected:
        raise SystemExit(f"Toifalar tartibi mos emas!\nImageFolder: {ds.classes}\nclasses.json: {expected}")
    return expected


# ───────────────────────── o'qitish ─────────────────────────

def run_epoch(model, loader, device, criterion, optimizer=None, scaler=None):
    """optimizer berilsa — o'qitadi, berilmasa — faqat baholaydi."""
    training = optimizer is not None
    model.train(training)
    total_loss, y_true, y_pred = 0.0, [], []

    with torch.set_grad_enabled(training):
        for images, labels in loader:
            images, labels = images.to(device), labels.to(device)

            with torch.autocast(device_type=device.type, enabled=scaler is not None):
                logits = model(images)                    # model taxmin qiladi
                loss = criterion(logits, labels)          # to'g'ri javobdan qancha uzoq?

            if training:
                optimizer.zero_grad(set_to_none=True)
                if scaler is not None:                    # GPU: mixed precision (tezroq)
                    scaler.scale(loss).backward()
                    scaler.step(optimizer)
                    scaler.update()
                else:
                    loss.backward()                       # qaysi og'irlik xatoga sababchi?
                    optimizer.step()                      # og'irliklarni ozgina to'g'irlaymiz

            total_loss += loss.item() * images.size(0)
            y_true.extend(labels.tolist())
            y_pred.extend(logits.argmax(dim=1).tolist())

    return total_loss / max(len(y_true), 1), y_true, y_pred


def train(cfg: Config) -> Path:
    set_seed(cfg.seed)
    data_dir = Path(cfg.data_dir)
    run_name = cfg.run_name or time.strftime("tomato_%Y%m%d_%H%M%S")
    run_dir = Path(cfg.output_dir) / run_name
    run_dir.mkdir(parents=True, exist_ok=True)
    setup_logging(run_dir)
    device = pick_device(cfg.device)

    # 1. Ma'lumot
    train_tf, eval_tf = build_transforms(cfg.image_size)
    train_full = datasets.ImageFolder(data_dir / "train", transform=train_tf)
    val_full = datasets.ImageFolder(data_dir / "val", transform=eval_tf)
    classes = check_class_order(train_full, data_dir)

    train_ds, val_ds = train_full, val_full
    if cfg.limit_per_class:
        train_ds = limit_dataset(train_full, cfg.limit_per_class)
        val_ds = limit_dataset(val_full, cfg.limit_per_class)

    loader_kwargs = dict(batch_size=cfg.batch_size, num_workers=cfg.workers, pin_memory=device.type == "cuda")
    train_loader = DataLoader(train_ds, shuffle=True, **loader_kwargs)
    val_loader = DataLoader(val_ds, shuffle=False, **loader_kwargs)

    # 2. Model — tayyor EfficientNet, oxirgi qatlami 1000 → len(classes) ga almashtiriladi
    model = timm.create_model(cfg.model_name, pretrained=cfg.pretrained, num_classes=len(classes))
    model.to(device)

    # 3. Loss, optimizer, scheduler
    weights = class_weights(labels_of(train_ds), len(classes)).to(device)
    criterion = nn.CrossEntropyLoss(weight=weights, label_smoothing=cfg.label_smoothing)
    optimizer = torch.optim.AdamW(model.parameters(), lr=cfg.lr, weight_decay=cfg.weight_decay)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=cfg.epochs)
    scaler = torch.amp.GradScaler("cuda") if device.type == "cuda" else None

    # Sozlamalar va toifalar — keyin "bu model qanday o'qitilgan edi?" degan savolga javob
    (run_dir / "config.json").write_text(json.dumps(asdict(cfg), indent=2), encoding="utf-8")
    (run_dir / "classes.json").write_text(json.dumps(classes, indent=2), encoding="utf-8")

    log.info("device=%s | model=%s | train=%d | val=%d | classes=%d",
             device, cfg.model_name, len(train_ds), len(val_ds), len(classes))

    # 4. Asosiy sikl
    history, best_f1 = [], -1.0
    for epoch in range(1, cfg.epochs + 1):
        t0 = time.time()
        train_loss, tr_true, tr_pred = run_epoch(model, train_loader, device, criterion, optimizer, scaler)
        val_loss, va_true, va_pred = run_epoch(model, val_loader, device, criterion)
        scheduler.step()

        tr = summarize(tr_true, tr_pred, classes)
        va = summarize(va_true, va_pred, classes)
        record = {
            "epoch": epoch,
            "train_loss": round(train_loss, 4),
            "train_acc": round(tr["accuracy"], 4),
            "val_loss": round(val_loss, 4),
            "val_acc": round(va["accuracy"], 4),
            "val_macro_f1": round(va["macro_f1"], 4),
            "lr": optimizer.param_groups[0]["lr"],
            "seconds": round(time.time() - t0, 1),
        }
        history.append(record)
        log.info("epoch %d/%d | train_loss %.4f acc %.3f | val_loss %.4f acc %.3f f1 %.3f | %.0fs",
                 epoch, cfg.epochs, train_loss, tr["accuracy"], val_loss,
                 va["accuracy"], va["macro_f1"], record["seconds"])

        if va["macro_f1"] > best_f1:
            best_f1 = va["macro_f1"]
            torch.save({"model_name": cfg.model_name, "classes": classes,
                        "image_size": cfg.image_size, "state_dict": model.state_dict()},
                       run_dir / "best.pt")
            (run_dir / "best_val_report.json").write_text(json.dumps(va, indent=2), encoding="utf-8")
            log.info("  ↳ yangi eng yaxshi model saqlandi (val macro F1 = %.4f)", best_f1)

        (run_dir / "metrics.json").write_text(json.dumps(history, indent=2), encoding="utf-8")

    # Eng zaif toifalar — keyingi ishni qayerga qaratishni ko'rsatadi
    report = json.loads((run_dir / "best_val_report.json").read_text(encoding="utf-8"))
    weakest = sorted(report["per_class"].items(), key=lambda kv: kv[1]["f1"])[:3]
    for name, m in weakest:
        log.info("zaif toifa: %-32s f1=%.3f recall=%.3f", name, m["f1"], m["recall"])

    log.info("Tayyor: %s", run_dir)
    return run_dir


def parse_args(argv: list[str] | None = None) -> Config:
    defaults = Config()
    p = argparse.ArgumentParser()
    for field, value in asdict(defaults).items():
        flag = "--" + field.replace("_", "-")
        if isinstance(value, bool):
            p.add_argument(flag.replace("--", "--no-"), dest=field, action="store_false")
        else:
            p.add_argument(flag, type=type(value), default=value)
    return Config(**vars(p.parse_args(argv)))


if __name__ == "__main__":
    train(parse_args())
