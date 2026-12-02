"""
Baholash va ONNX eksport — boshidan oxirigacha.

Kichik soxta model o'qitiladi → test'da baholanadi → ONNX'ga o'tkaziladi →
ONNX javoblari PyTorch bilan solishtiriladi.
"""

import json

import pytest

torch = pytest.importorskip("torch")
ort = pytest.importorskip("onnxruntime")
from PIL import Image  # noqa: E402

from ml.evaluation.evaluate import evaluate  # noqa: E402
from ml.export.export_onnx import export  # noqa: E402
from ml.training.model_io import load_checkpoint  # noqa: E402
from ml.training.train import Config, train  # noqa: E402

CLASSES = ["tomato_healthy", "tomato_late_blight", "tomato_mosaic_virus"]
SIZE = 64


@pytest.fixture(scope="module")
def trained_run(tmp_path_factory):
    """Bitta kichik model — moduldagi hamma testlar uchun (har biri qayta o'qitmasligi uchun)."""
    root = tmp_path_factory.mktemp("data")
    for split in ("train", "val", "test"):
        for i, cls in enumerate(CLASSES):
            d = root / split / cls
            d.mkdir(parents=True)
            for j in range(4):
                Image.new("RGB", (80, 80), (i * 80, 120, j * 40)).save(d / f"{j}.jpg")
    (root / "classes.json").write_text(json.dumps(CLASSES))

    cfg = Config(data_dir=str(root), output_dir=str(tmp_path_factory.mktemp("runs")),
                 run_name="smoke", pretrained=False, image_size=SIZE, epochs=1,
                 batch_size=4, workers=0, device="cpu")
    return train(cfg), root


@pytest.mark.smoke
def test_evaluate_writes_report_and_errors(trained_run):
    run_dir, data_dir = trained_run
    report = evaluate(run_dir, data_dir, split="test")

    assert report["num_images"] == len(CLASSES) * 4
    assert 0.0 <= report["macro_f1"] <= 1.0
    assert (run_dir / "test_report.json").exists()

    errors = json.loads((run_dir / "test_errors.json").read_text(encoding="utf-8"))
    assert len(errors) == round(report["num_images"] * (1 - report["accuracy"]))
    for e in errors:
        assert e["true"] != e["predicted"]
        assert e["true"] in CLASSES and e["predicted"] in CLASSES


@pytest.mark.smoke
def test_onnx_matches_pytorch(trained_run, tmp_path):
    """Eng muhim test: ONNX modeli PyTorch bilan AYNAN bir xil javob beradi."""
    run_dir, _ = trained_run
    onnx_path = export(run_dir, tmp_path, name="m")

    model, *_ = load_checkpoint(run_dir / "best.pt")
    x = torch.randn(5, 3, SIZE, SIZE)                # 5 ta rasm — dinamik batch ham tekshiriladi
    with torch.no_grad():
        expected = model(x).numpy()

    session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    actual = session.run(None, {"image": x.numpy()})[0]

    assert actual.shape == (5, len(CLASSES))
    assert abs(expected - actual).max() < 1e-4
    assert (expected.argmax(1) == actual.argmax(1)).all()


@pytest.mark.smoke
def test_metadata_is_complete(trained_run, tmp_path):
    """Backend pasportsiz ishlay olmaydi — undagi har bir maydon kerak."""
    run_dir, _ = trained_run
    export(run_dir, tmp_path, name="m")
    meta = json.loads((tmp_path / "m.json").read_text())

    assert meta["classes"] == CLASSES
    assert meta["input"]["shape"] == [None, 3, SIZE, SIZE]
    assert meta["preprocessing"]["center_crop"] == SIZE
    assert meta["preprocessing"]["mean"] == [0.485, 0.456, 0.406]
    assert len(meta["sha256"]) == 64
    assert "val" in meta["metrics"]
