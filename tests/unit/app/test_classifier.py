"""
LeafClassifier testlari.

Haqiqiy model (16 MB) CI'da yo'q, shuning uchun test ichida KICHKINA ONNX model yasaymiz:
    rasm → har bir rang kanalining o'rtachasi → 3 ta toifa
    qizil rasm → "red", yashil → "green", ko'k → "blue"
Javobni oldindan bilamiz — shuning uchun birlashtirish va ishonch mantig'ini aniq tekshira olamiz.
"""

import hashlib
import json
from pathlib import Path
import random

import numpy as np
import pytest
from PIL import Image

onnx = pytest.importorskip("onnx")
from onnx import TensorProto, helper  # noqa: E402

from app.ai.vision.classifier import (  # noqa: E402
    LeafClassifier,
    ModelIntegrityError,
    ReviewReason,
)

CLASSES = ["red", "green", "blue"]
CROP = 32


def build_tiny_model(path: Path) -> None:
    """image (N,3,H,W) → GlobalAveragePool → (N,3) → ×5 → logits. Kanal = toifa."""
    nodes = [
        helper.make_node("GlobalAveragePool", ["image"], ["pooled"]),
        helper.make_node("Flatten", ["pooled"], ["flat"]),
        helper.make_node("Mul", ["flat", "scale"], ["logits"]),
    ]
    graph = helper.make_graph(
        nodes, "tiny",
        [helper.make_tensor_value_info("image", TensorProto.FLOAT, [None, 3, CROP, CROP])],
        [helper.make_tensor_value_info("logits", TensorProto.FLOAT, [None, 3])],
        initializer=[helper.make_tensor("scale", TensorProto.FLOAT, [], [5.0])],
    )
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 18)])
    model.ir_version = 9
    onnx.save(model, str(path))


@pytest.fixture
def model_dir(tmp_path):
    onnx_path = tmp_path / "tiny.onnx"
    build_tiny_model(onnx_path)
    passport = {
        "name": "tiny", "file": "tiny.onnx",
        "sha256": hashlib.sha256(onnx_path.read_bytes()).hexdigest(),
        "classes": CLASSES,
        "preprocessing": {"resize_shorter_side": 36, "center_crop": CROP,
                          "mean": [0.485, 0.456, 0.406], "std": [0.229, 0.224, 0.225]},
    }
    (tmp_path / "tiny.json").write_text(json.dumps(passport))
    return tmp_path


@pytest.fixture
def clf(model_dir):
    return LeafClassifier(model_dir / "tiny.json")


def solid(rgb, size=(60, 40)) -> Image.Image:
    return Image.new("RGB", size, rgb)


RED, GREEN, BLUE, GRAY = (230, 20, 20), (20, 230, 20), (20, 20, 230), (128, 128, 128)


# ───────────────────────── yuklash ─────────────────────────

def test_loads_passport(clf):
    assert clf.classes == CLASSES
    assert clf.passport.crop == CROP


def test_missing_onnx_file_raises(model_dir):
    (model_dir / "tiny.onnx").unlink()
    with pytest.raises(FileNotFoundError):
        LeafClassifier(model_dir / "tiny.json")


def test_replaced_model_is_detected(model_dir):
    """Kimdir .onnx faylni almashtirib, pasportni yangilamasa — ilova ishga tushmasligi kerak."""
    with open(model_dir / "tiny.onnx", "ab") as f:
        f.write(b"\x00")
    with pytest.raises(ModelIntegrityError):
        LeafClassifier(model_dir / "tiny.json")


# ───────────────────────── rasmni tayyorlash ─────────────────────────

@pytest.mark.parametrize("size", [(60, 40), (40, 60), (100, 100), (37, 300)])
def test_preprocess_shape_and_dtype(clf, size):
    x = clf.preprocess(solid(RED, size))
    assert x.shape == (3, CROP, CROP)
    assert x.dtype == np.float32


def test_preprocess_matches_training_transform(clf):
    """
    ENG MUHIM TEST: backend rasmni o'qitishdagi bilan AYNAN bir xil tayyorlashi kerak.
    Farq bo'lsa, model "jimgina" yomonlashadi — xato chiqmaydi, faqat javoblar noto'g'ri bo'ladi.
    """
    pytest.importorskip("torch")
    from torchvision import transforms

    from ml.training.model_io import IMAGENET_MEAN, IMAGENET_STD

    rng = np.random.default_rng(0)
    img = Image.fromarray(rng.integers(0, 255, (73, 111, 3), dtype=np.uint8))
    training_tf = transforms.Compose([
        transforms.Resize(36), transforms.CenterCrop(CROP),
        transforms.ToTensor(), transforms.Normalize(IMAGENET_MEAN, IMAGENET_STD),
    ])
    expected = training_tf(img).numpy()
    assert np.abs(clf.preprocess(img) - expected).max() < 1e-5


# ───────────────────────── bashorat ─────────────────────────

def test_single_image_prediction(clf):
    p = clf.predict([solid(GREEN)])
    assert p.best.class_id == "green"
    assert p.best.probability > 0.9
    assert not p.needs_review
    assert p.model_name == "tiny"


def test_probabilities_sum_to_one(clf):
    probs = clf.predict_proba([solid(RED), solid(GRAY)])
    assert np.allclose(probs.sum(axis=1), 1.0)


def test_top_is_sorted(clf):
    top = clf.predict([solid((200, 120, 20))]).top
    assert [s.probability for s in top] == sorted((s.probability for s in top), reverse=True)
    assert len(top) == 3


def test_multiple_images_are_averaged(clf):
    p = clf.predict([solid(RED), solid(RED), solid(GREEN)])
    assert p.best.class_id == "red"
    assert [s.class_id for s in p.per_image] == ["red", "red", "green"]


def test_disagreeing_images_go_to_review(clf):
    p = clf.predict([solid(RED), solid(RED), solid(GREEN)])
    assert p.needs_review
    assert ReviewReason.IMAGES_DISAGREE in p.review_reasons


def test_uncertain_image_goes_to_review(clf):
    """Kulrang rasm — uchala kanal teng → model ikkilanadi → agronomga."""
    p = clf.predict([solid(GRAY)])
    assert p.needs_review
    assert p.review_reasons == [ReviewReason.LOW_CONFIDENCE]


def test_confidence_threshold_is_configurable(model_dir):
    pale_green = solid((90, 140, 90))                  # yashil, lekin unchalik aniq emas (~96%)
    normal = LeafClassifier(model_dir / "tiny.json")
    strict = LeafClassifier(model_dir / "tiny.json", min_confidence=0.99)
    assert not normal.predict([pale_green]).needs_review
    assert strict.predict([pale_green]).needs_review


@pytest.mark.parametrize("n", [0, 6])
def test_image_count_limits(clf, n):
    with pytest.raises(ValueError):
        clf.predict([solid(RED)] * n)


# ───────────────────────── haqiqiy model (bo'lsa) ─────────────────────────

REAL_PASSPORT = Path("models/tomato_leaf_v1.json")
REAL_TEST_DIR = Path("ml/data/processed/tomato_leaf/test")


@pytest.mark.skipif(not (REAL_PASSPORT.exists() and Path("models/tomato_leaf_v1.onnx").exists()
                         and REAL_TEST_DIR.exists()),
                    reason="haqiqiy model yoki dataset yo'q (CI'da)")
def test_real_model_recognizes_test_images():
    """Backend orqali ham model test rasmlarini taniydi — o'qitishdagi natija saqlanganini tasdiqlaydi."""
    clf = LeafClassifier(REAL_PASSPORT)
    correct = total = 0
    for class_dir in sorted(REAL_TEST_DIR.iterdir()):
        files = sorted(class_dir.iterdir())
        random.Random(0).shuffle(files)
        for f in files[:10]:
            total += 1
            correct += clf.predict([Image.open(f)]).best.class_id == class_dir.name
    assert correct / total > 0.95, f"{correct}/{total}"
