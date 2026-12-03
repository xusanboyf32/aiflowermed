"""LocalImageStorage testlari."""

import uuid

import pytest

from app.storage.local import LocalImageStorage


@pytest.fixture
def storage(tmp_path):
    return LocalImageStorage(tmp_path / "storage")


def test_save_and_read(storage):
    did = uuid.uuid4()
    path = storage.save(did, 0, b"rasm", "barg.JPG")
    assert path == f"diagnoses/{did}/0.jpg"
    assert storage.read(path) == b"rasm"


@pytest.mark.parametrize("name,ext", [
    ("a.jpeg", ".jpg"), ("a.PNG", ".png"), ("a.webp", ".webp"),
    ("a.exe", ".bin"), (None, ".bin"), ("../../evil.jpg", ".jpg"),
])
def test_extension_is_normalized(storage, name, ext):
    assert storage.save(uuid.uuid4(), 0, b"x", name).endswith(ext)


def test_original_filename_is_never_used_as_path(storage, tmp_path):
    path = storage.save(uuid.uuid4(), 3, b"x", "../../../../etc/passwd.jpg")
    assert ".." not in path and "passwd" not in path


def test_read_outside_storage_is_refused(storage, tmp_path):
    (tmp_path / "secret.txt").write_text("maxfiy")
    with pytest.raises(ValueError):
        storage.read("../secret.txt")
