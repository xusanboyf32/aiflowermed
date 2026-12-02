"""
Smoke test: o'qitish skripti boshidan oxirigacha xatosiz ishlaydimi?

Model aniqligini TEKSHIRMAYDI (buning uchun tests/evals bo'ladi).
Faqat: ma'lumot yuklanadi → model yaratiladi → 1 epoch o'tadi → fayllar saqlanadi.
Kichik soxta rasmlar, pretrained=False (internet kerak emas), CPU — bir necha soniya.
"""

import json

import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("timm")
from PIL import Image  # noqa: E402

from ml.training.train import Config, check_class_order, class_weights, train  # noqa: E402

CLASSES = ["tomato_healthy", "tomato_late_blight", "tomato_mosaic_virus"]


@pytest.fixture
def tiny_dataset(tmp_path):
    root = tmp_path / "data"
    for split in ("train", "val"):
        for i, cls in enumerate(CLASSES):
            d = root / split / cls
            d.mkdir(parents=True)
            for j in range(4):
                Image.new("RGB", (80, 80), (i * 80, 120, j * 40)).save(d / f"{j}.jpg")
    (root / "classes.json").write_text(json.dumps(CLASSES))
    return root


def make_cfg(data_dir, out_dir, **kw):
    base = dict(data_dir=str(data_dir), output_dir=str(out_dir), run_name="smoke",
                pretrained=False, image_size=64, epochs=1, batch_size=4,
                workers=0, device="cpu")
    base.update(kw)
    return Config(**base)


@pytest.mark.smoke
def test_training_runs_and_saves_artifacts(tiny_dataset, tmp_path):
    run_dir = train(make_cfg(tiny_dataset, tmp_path / "runs"))

    for name in ("best.pt", "config.json", "classes.json", "metrics.json", "train.log"):
        assert (run_dir / name).exists(), f"{name} saqlanmadi"

    metrics = json.loads((run_dir / "metrics.json").read_text())
    assert len(metrics) == 1
    assert {"train_loss", "val_acc", "val_macro_f1"} <= metrics[0].keys()


@pytest.mark.smoke
def test_saved_model_outputs_one_score_per_class(tiny_dataset, tmp_path):
    import timm

    run_dir = train(make_cfg(tiny_dataset, tmp_path / "runs"))
    ckpt = torch.load(run_dir / "best.pt", map_location="cpu")

    model = timm.create_model(ckpt["model_name"], pretrained=False, num_classes=len(ckpt["classes"]))
    model.load_state_dict(ckpt["state_dict"])
    model.eval()

    with torch.no_grad():
        out = model(torch.randn(2, 3, 64, 64))
    assert out.shape == (2, len(CLASSES))
    assert ckpt["classes"] == CLASSES


def test_class_order_mismatch_is_caught(tiny_dataset):
    from torchvision import datasets

    (tiny_dataset / "classes.json").write_text(json.dumps(list(reversed(CLASSES))))
    ds = datasets.ImageFolder(tiny_dataset / "train")
    with pytest.raises(SystemExit, match="tartibi mos emas"):
        check_class_order(ds, tiny_dataset)


def test_rare_class_gets_bigger_weight():
    labels = [0] * 90 + [1] * 10
    w = class_weights(labels, 2)
    assert w[1] > w[0]
    assert w[1] / w[0] == pytest.approx(9.0)
