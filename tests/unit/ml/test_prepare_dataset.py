"""
prepare_dataset.py uchun unit testlar.

Haqiqiy rasmlar kerak emas: har bir test vaqtinchalik papkada (tmp_path)
soxta "rasm" fayllar yaratadi. Shuning uchun testlar soniyaning bir qismida ishlaydi.
"""

import json
from pathlib import Path

import pytest

from ml.data.prepare_dataset import CLASS_MAP, prepare_dataset, split_files

FILES_PER_CLASS = 20


# ───────────────────────── fixtures ─────────────────────────

@pytest.fixture
def fake_source(tmp_path: Path) -> Path:
    """PlantVillage tuzilmasini takrorlaydi: har toifada 20 ta soxta .JPG fayl."""
    source = tmp_path / "source"
    for folder_name in CLASS_MAP:
        class_dir = source / folder_name
        class_dir.mkdir(parents=True)
        for i in range(FILES_PER_CLASS):
            # har fayl mazmuni har xil — haqiqiy rasmlardek
            (class_dir / f"img_{i:03d}.JPG").write_bytes(f"{folder_name}-{i}".encode())
    return source


def files_in(split_dir: Path) -> set[str]:
    """Qism ichidagi barcha fayllar: {'tomato_healthy/img_001.JPG', ...}"""
    return {f"{p.parent.name}/{p.name}" for p in split_dir.rglob("*") if p.is_file()}


# ───────────────────────── split_files (sof funksiya) ─────────────────────────

def test_split_files_ratios():
    files = [Path(f"{i}.jpg") for i in range(100)]
    parts = split_files(files, val_ratio=0.15, test_ratio=0.15, seed=42)

    assert len(parts["train"]) == 70
    assert len(parts["val"]) == 15
    assert len(parts["test"]) == 15


def test_split_files_does_not_lose_or_duplicate_files():
    files = [Path(f"{i}.jpg") for i in range(37)]          # "noqulay" son
    parts = split_files(files, 0.15, 0.15, seed=1)

    all_out = parts["train"] + parts["val"] + parts["test"]
    assert sorted(all_out) == sorted(files)                 # hech biri yo'qolmagan
    assert len(all_out) == len(set(all_out))                # hech biri ikki marta yo'q


def test_split_files_does_not_depend_on_input_order():
    files = [Path(f"{i}.jpg") for i in range(50)]
    a = split_files(files, 0.15, 0.15, seed=42)
    b = split_files(list(reversed(files)), 0.15, 0.15, seed=42)
    assert a == b


# ───────────────────────── prepare_dataset (to'liq jarayon) ─────────────────────────

def test_every_class_present_in_every_split(fake_source, tmp_path):
    out = tmp_path / "out"
    prepare_dataset(fake_source, out)

    for split in ("train", "val", "test"):
        class_dirs = {p.name for p in (out / split).iterdir()}
        assert class_dirs == set(CLASS_MAP.values()), f"{split} da toifa yetishmayapti"


def test_no_data_leakage_between_splits(fake_source, tmp_path):
    """Eng muhim test: bitta rasm ikki qismga tushsa, model imtihon savolini oldindan ko'rgan bo'ladi."""
    out = tmp_path / "out"
    prepare_dataset(fake_source, out)

    train, val, test = (files_in(out / s) for s in ("train", "val", "test"))

    assert train.isdisjoint(val)
    assert train.isdisjoint(test)
    assert val.isdisjoint(test)
    assert len(train | val | test) == len(CLASS_MAP) * FILES_PER_CLASS


def test_same_seed_gives_same_split(fake_source, tmp_path):
    """Reproducibility: Colab'da ham, kompyuterda ham bir xil bo'linish chiqishi kerak."""
    prepare_dataset(fake_source, tmp_path / "a", seed=42)
    prepare_dataset(fake_source, tmp_path / "b", seed=42)

    for split in ("train", "val", "test"):
        assert files_in(tmp_path / "a" / split) == files_in(tmp_path / "b" / split)


def test_different_seed_gives_different_split(fake_source, tmp_path):
    prepare_dataset(fake_source, tmp_path / "a", seed=1)
    prepare_dataset(fake_source, tmp_path / "b", seed=2)

    assert files_in(tmp_path / "a" / "test") != files_in(tmp_path / "b" / "test")


def test_classes_json_is_sorted_and_complete(fake_source, tmp_path):
    """Model raqam qaytaradi (masalan 3). Qaysi raqam qaysi kasallik — shu fayl belgilaydi."""
    out = tmp_path / "out"
    prepare_dataset(fake_source, out)

    classes = json.loads((out / "classes.json").read_text(encoding="utf-8"))
    assert classes == sorted(CLASS_MAP.values())


def test_summary_matches_files_on_disk(fake_source, tmp_path):
    out = tmp_path / "out"
    summary = prepare_dataset(fake_source, out)

    for split, counts in summary.items():
        for class_id, count in counts.items():
            assert len(list((out / split / class_id).iterdir())) == count


def test_non_image_files_are_ignored(fake_source, tmp_path):
    (fake_source / "Tomato___healthy" / "Thumbs.db").write_bytes(b"windows junk")
    (fake_source / "Tomato___healthy" / "notes.txt").write_text("x")
    out = tmp_path / "out"

    prepare_dataset(fake_source, out)

    all_files = {p.name for p in out.rglob("*") if p.is_file()}
    assert "Thumbs.db" not in all_files
    assert "notes.txt" not in all_files


def test_old_output_is_removed(fake_source, tmp_path):
    out = tmp_path / "out"
    (out / "train" / "eski_toifa").mkdir(parents=True)
    (out / "train" / "eski_toifa" / "old.jpg").write_bytes(b"old")

    prepare_dataset(fake_source, out)

    assert not (out / "train" / "eski_toifa").exists()


# ───────────────────────── xato holatlar ─────────────────────────

def test_missing_source_raises(tmp_path):
    with pytest.raises(SystemExit, match="Manba topilmadi"):
        prepare_dataset(tmp_path / "yoq", tmp_path / "out")


def test_missing_class_folder_raises(fake_source, tmp_path):
    for f in (fake_source / "Tomato___healthy").iterdir():
        f.unlink()
    (fake_source / "Tomato___healthy").rmdir()

    with pytest.raises(SystemExit, match="Toifa papkasi topilmadi"):
        prepare_dataset(fake_source, tmp_path / "out")


def test_empty_class_folder_raises(fake_source, tmp_path):
    for f in (fake_source / "Tomato___healthy").iterdir():
        f.unlink()

    with pytest.raises(SystemExit, match="Bo'sh"):
        prepare_dataset(fake_source, tmp_path / "out")
