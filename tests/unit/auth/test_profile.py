"""Profil maydonlari: ism va telefonni tekshirish va bir xil ko'rinishga keltirish."""

import pytest

from app.auth.profile import ProfileError, clean_name, clean_phone


@pytest.mark.parametrize("raw,clean", [
    ("+998 90 123-45-67", "+998901234567"),
    ("998901234567", "+998901234567"),
    ("90 123 45 67", "+998901234567"),
    ("(90) 123-45-67", "+998901234567"),
    ("  +998901234567  ", "+998901234567"),
    ("", None),
    (None, None),
])
def test_phone(raw, clean):
    assert clean_phone(raw) == clean


@pytest.mark.parametrize("raw", ["+7 912 345 67 89", "12345", "+998 90 123 45 6", "90-abc-45-67", "+998 90 123 45 678"])
def test_bad_phone(raw):
    with pytest.raises(ProfileError):
        clean_phone(raw)


@pytest.mark.parametrize("raw,clean", [
    ("Rustam", "Rustam"),
    ("  Ro‘zimurod ", "Ro'zimurod"),          # boshqa apostrof → '
    ("Abdu-Rahmon", "Abdu-Rahmon"),
    ("Mirzo   Ulug'bek", "Mirzo Ulug'bek"),   # ortiqcha bo'sh joy
    ("Шаҳноза", "Шаҳноза"),                   # kirill
    ("", None),
    (None, None),
])
def test_name(raw, clean):
    assert clean_name(raw, "Ism") == clean


@pytest.mark.parametrize("raw", ["Rustam1", "-Rustam", "'Ali", "Ali--Vali", "<script>", "a" * 51])
def test_bad_name(raw):
    with pytest.raises(ProfileError, match="Ism"):
        clean_name(raw, "Ism")
