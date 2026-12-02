"""
PyTorch modelini (best.pt) ONNX formatiga o'tkazadi — backend shu faylni ishlatadi.

    python -m ml.export.export_onnx --run-dir ml/runs/tomato_leaf_v1

Natija (models/ papkasida):
    tomato_leaf_v1.onnx   — model (backend'ga PyTorch kerak emas, faqat onnxruntime)
    tomato_leaf_v1.json   — "pasport": toifalar, rasm o'lchami, normallashtirish, metrikalar

Nega ONNX?
    PyTorch ~2 GB kutubxona, o'qitish uchun mo'ljallangan.
    onnxruntime ~50 MB, faqat ishlatish (inference) uchun va CPU'da tezroq.
    Backend serveri yengil va tez bo'ladi.

Nega "pasport" (.json)?
    .onnx fayl faqat raqamlarni biladi: "3-chiqish = 0.94".
    3 qaysi kasallik, rasmni qanday kichraytirish, qanday normallashtirish —
    bularni backend pasportdan o'qiydi. Ular o'qitishdagi bilan bir xil bo'lmasa,
    model xato javob beradi va hech qanday xato xabari chiqmaydi.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort
import torch

from ml.training.model_io import IMAGENET_MEAN, IMAGENET_STD, RESIZE_RATIO, load_checkpoint

log = logging.getLogger("export")

OPSET = 18
TOLERANCE = 1e-4          # PyTorch va ONNX javoblari orasidagi ruxsat etilgan farq


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_equivalence(model: torch.nn.Module, onnx_path: Path, image_size: int, n: int = 4) -> float:
    """
    Bir xil tasodifiy rasmlarni PyTorch va ONNX'ga beramiz — javoblar bir xil bo'lishi SHART.
    Eksportda xato bo'lsa, model "jim" buziladi: ishlaydi, lekin noto'g'ri javob beradi.
    """
    x = torch.randn(n, 3, image_size, image_size)
    with torch.no_grad():
        expected = model(x).numpy()

    session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    actual = session.run(None, {"image": x.numpy()})[0]

    diff = float(np.abs(expected - actual).max())
    if diff > TOLERANCE:
        raise SystemExit(f"❌ ONNX va PyTorch javoblari farq qiladi: max diff = {diff:.2e}")
    if not (expected.argmax(1) == actual.argmax(1)).all():
        raise SystemExit("❌ ONNX boshqa toifani tanlayapti!")
    return diff


def export(run_dir: Path, output_dir: Path, name: str | None = None) -> Path:
    name = name or run_dir.name
    output_dir.mkdir(parents=True, exist_ok=True)
    onnx_path = output_dir / f"{name}.onnx"

    model, classes, image_size, model_name = load_checkpoint(run_dir / "best.pt", "cpu")
    dummy = torch.randn(1, 3, image_size, image_size)

    torch.onnx.export(
        model, dummy, str(onnx_path),
        input_names=["image"], output_names=["logits"],
        dynamic_shapes=({0: torch.export.Dim("batch", min=1, max=256)},),  # 1 yoki 32 ta rasm — farqi yo'q
        opset_version=OPSET,
        dynamo=True,
        external_data=False,          # bitta fayl bo'lib saqlansin (.onnx + .data emas)
    )
    diff = check_equivalence(model, onnx_path, image_size)
    log.info("✅ PyTorch ≡ ONNX (max farq %.2e)", diff)

    metadata = {
        "name": name,
        "format": "onnx",
        "file": onnx_path.name,
        "sha256": sha256(onnx_path),
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "architecture": model_name,
        "source_run": run_dir.name,
        "input": {"name": "image", "shape": [None, 3, image_size, image_size], "dtype": "float32"},
        "output": {"name": "logits", "apply": "softmax"},
        "preprocessing": {
            "color": "RGB",
            "resize_shorter_side": int(image_size * RESIZE_RATIO),
            "center_crop": image_size,
            "scale": "pixel / 255",
            "mean": list(IMAGENET_MEAN),
            "std": list(IMAGENET_STD),
        },
        "classes": classes,
        "metrics": {},
    }
    for split in ("val", "test"):
        report_file = run_dir / ("best_val_report.json" if split == "val" else "test_report.json")
        if report_file.exists():
            r = json.loads(report_file.read_text(encoding="utf-8"))
            metadata["metrics"][split] = {"accuracy": round(r["accuracy"], 4),
                                          "macro_f1": round(r["macro_f1"], 4)}

    meta_path = output_dir / f"{name}.json"
    meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    log.info("Tayyor: %s (%.1f MB) + %s", onnx_path, onnx_path.stat().st_size / 1e6, meta_path.name)
    return onnx_path


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(message)s",
                        datefmt="%H:%M:%S")
    p = argparse.ArgumentParser()
    p.add_argument("--run-dir", required=True)
    p.add_argument("--output-dir", default="models")
    p.add_argument("--name", default=None)
    a = p.parse_args(argv)
    export(Path(a.run_dir), Path(a.output_dir), a.name)


if __name__ == "__main__":
    main()
