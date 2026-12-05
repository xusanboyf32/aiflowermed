"""
Bargni tasniflovchi — backend'ning "ko'zi".

Vazifasi:
    1. Model pasportini (models/<nom>.json) o'qiydi va .onnx fayl o'sha fayl ekanini tekshiradi
    2. Rasmni AYNAN o'qitishdagidek tayyorlaydi (o'lcham, kesish, normallashtirish)
    3. 1–5 ta rasmni modelga beradi va natijalarni birlashtiradi (eng xavfli rasm bo'yicha)
    4. Javobga ishonish mumkinmi yoki agronom ko'rishi kerakmi — shuni belgilaydi

PyTorch kerak emas — faqat onnxruntime, numpy, Pillow (yengil va tez).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image

MAX_IMAGES = 5


class ModelIntegrityError(RuntimeError):
    """Model fayli pasportdagi bilan mos emas (almashtirilgan yoki buzilgan)."""


class ReviewReason(str, Enum):
    LOW_CONFIDENCE = "low_confidence"        # model kamida bitta rasmda ikkilanyapti
    IMAGES_DISAGREE = "images_disagree"      # rasmlar ikki xil KASALLIK ko'rsatyapti


@dataclass(frozen=True)
class ClassScore:
    class_id: str
    probability: float


@dataclass(frozen=True)
class Prediction:
    top: list[ClassScore]                    # asosiy (eng xavfli) rasmning eng ehtimoliy 3 toifasi
    per_image: list[ClassScore]              # har bir rasm uchun model nima dedi
    needs_review: bool                       # True → agronomga yuboriladi
    review_reasons: list[ReviewReason]
    model_name: str

    @property
    def best(self) -> ClassScore:
        return self.top[0]


@dataclass(frozen=True)
class ModelPassport:
    name: str
    onnx_path: Path
    sha256: str
    classes: list[str]
    resize: int
    crop: int
    mean: np.ndarray
    std: np.ndarray

    @classmethod
    def load(cls, path: str | Path) -> "ModelPassport":
        path = Path(path)
        meta = json.loads(path.read_text(encoding="utf-8"))
        pre = meta["preprocessing"]
        return cls(
            name=meta["name"],
            onnx_path=path.parent / meta["file"],
            sha256=meta["sha256"],
            classes=list(meta["classes"]),
            resize=int(pre["resize_shorter_side"]),
            crop=int(pre["center_crop"]),
            mean=np.asarray(pre["mean"], dtype=np.float32).reshape(3, 1, 1),
            std=np.asarray(pre["std"], dtype=np.float32).reshape(3, 1, 1),
        )


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _softmax(logits: np.ndarray) -> np.ndarray:
    z = logits - logits.max(axis=1, keepdims=True)       # katta sonlarda to'lib ketmasligi uchun
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


class LeafClassifier:
    """
    Ilova ishga tushganda BIR MARTA yaratiladi (model xotiraga yuklanadi),
    keyin har bir so'rovda predict() chaqiriladi.
    """

    def __init__(self, passport_path: str | Path, min_confidence: float = 0.70,
                 verify_checksum: bool = True, priority: list[str] | None = None):
        """
        priority — kasalliklar xavflilik tartibida (birinchisi eng xavfli).
            Ro'yxatda yo'q toifa (masalan, "sog'lom") — kasallik emas, eng past o'rinda.
            Berilmasa — hamma toifa teng kasallik deb hisoblanadi.
        """
        self.passport = ModelPassport.load(passport_path)
        self.min_confidence = min_confidence
        self.priority = priority

        if not self.passport.onnx_path.exists():
            raise FileNotFoundError(f"Model fayli topilmadi: {self.passport.onnx_path}")
        if verify_checksum and _sha256(self.passport.onnx_path) != self.passport.sha256:
            raise ModelIntegrityError(
                f"{self.passport.onnx_path.name} pasportdagi sha256 bilan mos emas. "
                "Model almashtirilgan, lekin pasport yangilanmagan bo'lishi mumkin."
            )

        self.session = ort.InferenceSession(str(self.passport.onnx_path),
                                            providers=["CPUExecutionProvider"])
        self.input_name = self.session.get_inputs()[0].name

    @property
    def classes(self) -> list[str]:
        return self.passport.classes

    # ───────────── rasmni tayyorlash (o'qitishdagi eval_transform bilan bir xil) ─────────────

    def preprocess(self, img: Image.Image) -> np.ndarray:
        """PIL rasm → (3, crop, crop) float32 massiv."""
        p = self.passport
        img = img.convert("RGB")

        # 1. Qisqa tomonni `resize` ga keltirish (proporsiya saqlanadi)
        w, h = img.size
        if w <= h:
            new_w, new_h = p.resize, int(p.resize * h / w)
        else:
            new_w, new_h = int(p.resize * w / h), p.resize
        img = img.resize((new_w, new_h), Image.BILINEAR)

        # 2. Markazdan kvadrat kesish
        left = int(round((new_w - p.crop) / 2.0))
        top = int(round((new_h - p.crop) / 2.0))
        img = img.crop((left, top, left + p.crop, top + p.crop))

        # 3. 0..255 → 0..1 → ImageNet normallashtirish, kanallar oldinga (H,W,3 → 3,H,W)
        x = np.asarray(img, dtype=np.float32).transpose(2, 0, 1) / 255.0
        return (x - p.mean) / p.std

    # ───────────────────────── bashorat ─────────────────────────

    def predict_proba(self, images: list[Image.Image]) -> np.ndarray:
        """(rasmlar soni, toifalar soni) — har bir rasm uchun ehtimollar."""
        batch = np.stack([self.preprocess(im) for im in images]).astype(np.float32)
        logits = self.session.run(None, {self.input_name: batch})[0]
        return _softmax(logits)

    def predict(self, images: list[Image.Image], top_k: int = 3) -> Prediction:
        if not images:
            raise ValueError("Kamida bitta rasm kerak")
        if len(images) > MAX_IMAGES:
            raise ValueError(f"Ko'pi bilan {MAX_IMAGES} ta rasm")

        probs = self.predict_proba(images)
        per_image_ids = probs.argmax(axis=1).tolist()
        per_image = [ClassScore(self.classes[i], round(float(probs[n, i]), 4))
                     for n, i in enumerate(per_image_ids)]

        # Asosiy rasm — eng xavfli kasallik ko'rsatgani. O'rtacha OLINMAYDI:
        # 1 ta kasal + 3 ta sog'lom barg = o'simlik kasal (o'rtacha "sog'lom" derdi).
        key = min(range(len(images)), key=lambda n: (self._rank(per_image[n].class_id),
                                                     -per_image[n].probability))
        order = np.argsort(probs[key])[::-1][:top_k]
        top = [ClassScore(self.classes[i], round(float(probs[key, i]), 4)) for i in order]

        reasons = []
        if any(s.probability < self.min_confidence for s in per_image):
            reasons.append(ReviewReason.LOW_CONFIDENCE)
        diseases = {s.class_id for s in per_image if self._is_disease(s.class_id)}
        if len(diseases) > 1:                       # sog'lom + kasal — ziddiyat emas
            reasons.append(ReviewReason.IMAGES_DISAGREE)

        return Prediction(top=top, per_image=per_image, needs_review=bool(reasons),
                          review_reasons=reasons, model_name=self.passport.name)

    def _is_disease(self, class_id: str) -> bool:
        return self.priority is None or class_id in self.priority

    def _rank(self, class_id: str) -> int:
        """Kichik son — xavfliroq. Kasallik bo'lmagan toifa — oxirida."""
        if self.priority is None:
            return 0
        return self.priority.index(class_id) if class_id in self.priority else len(self.priority)
