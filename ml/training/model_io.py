"""
Model va rasmni tayyorlash — o'qitish, baholash va eksport uchun UMUMIY joy.

Nega alohida fayl?
    Rasm qanday tayyorlanishi (o'lcham, normallashtirish) o'qitishda, baholashda
    va backend'da AYNAN bir xil bo'lishi shart. Bir joyda yozilsa — farq qilib qolmaydi.
"""

from __future__ import annotations

from pathlib import Path

import timm
import torch
from torchvision import transforms

IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)
RESIZE_RATIO = 1.14          # avval 224*1.14≈255 ga kichraytiriladi, keyin markazdan 224 kesiladi


def eval_transform(image_size: int) -> transforms.Compose:
    """Baholash va inference uchun — augmentatsiyasiz, har doim bir xil."""
    return transforms.Compose([
        transforms.Resize(int(image_size * RESIZE_RATIO)),
        transforms.CenterCrop(image_size),
        transforms.ToTensor(),
        transforms.Normalize(IMAGENET_MEAN, IMAGENET_STD),
    ])


def load_checkpoint(path: str | Path, device: str | torch.device = "cpu"):
    """best.pt → (model, classes, image_size). Model eval() rejimida qaytadi."""
    ckpt = torch.load(path, map_location=device)
    model = timm.create_model(ckpt["model_name"], pretrained=False, num_classes=len(ckpt["classes"]))
    model.load_state_dict(ckpt["state_dict"])
    model.to(device).eval()
    return model, ckpt["classes"], ckpt["image_size"], ckpt["model_name"]
