"""JWT access token va refresh token."""

import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.auth.tokens import (
    InvalidToken,
    create_access_token,
    decode_access_token,
    hash_refresh_token,
    new_refresh_token,
)

SECRET = "s" * 48
USER = uuid.uuid4()


def test_roundtrip():
    now = datetime.now(timezone.utc).replace(microsecond=999_000) - timedelta(seconds=5)
    claims = decode_access_token(create_access_token(USER, SECRET, 15, now=now), SECRET)
    assert claims.user_id == USER
    assert claims.issued_at == int(now.timestamp())                  # butun soniya


def test_payload_has_no_secrets():
    """JWT ichi shifrlanmagan — har kim o'qiy oladi. U yerda faqat ID va vaqtlar."""
    payload = jwt.decode(create_access_token(USER, SECRET, 15), options={"verify_signature": False})
    assert set(payload) == {"sub", "type", "iss", "iat", "exp"}


def test_roundtrip_fresh_token():
    assert decode_access_token(create_access_token(USER, SECRET, 15), SECRET).user_id == USER


def test_expires():
    old = datetime.now(timezone.utc) - timedelta(minutes=16)
    with pytest.raises(InvalidToken):
        decode_access_token(create_access_token(USER, SECRET, 15, now=old), SECRET)


def test_wrong_secret():
    with pytest.raises(InvalidToken):
        decode_access_token(create_access_token(USER, SECRET, 15), "boshqa-kalit-" + "x" * 40)


def test_tampered_token():
    """Ichidagi user ID'ni o'zgartirsa — imzo mos kelmaydi."""
    header, payload, signature = create_access_token(USER, SECRET, 15).split(".")
    other = create_access_token(uuid.uuid4(), SECRET, 15).split(".")[1]
    with pytest.raises(InvalidToken):
        decode_access_token(f"{header}.{other}.{signature}", SECRET)


def test_alg_none_is_rejected():
    """Mashhur hujum: imzosiz token ("alg": "none")."""
    now = datetime.now(timezone.utc)
    forged = jwt.encode({"sub": str(USER), "type": "access", "iss": "aiflowermed", "iat": now,
                         "exp": now + timedelta(minutes=15)}, key=None, algorithm="none")
    with pytest.raises(InvalidToken):
        decode_access_token(forged, SECRET)


def test_non_access_token_is_rejected():
    now = datetime.now(timezone.utc)
    other = jwt.encode({"sub": str(USER), "type": "refresh", "iss": "aiflowermed", "iat": now,
                        "exp": now + timedelta(minutes=15)}, SECRET, algorithm="HS256")
    with pytest.raises(InvalidToken):
        decode_access_token(other, SECRET)


@pytest.mark.parametrize("garbage", ["", "abc", "a.b.c"])
def test_garbage(garbage):
    with pytest.raises(InvalidToken):
        decode_access_token(garbage, SECRET)


def test_refresh_tokens_are_random_and_hashed():
    raw1, h1 = new_refresh_token()
    raw2, h2 = new_refresh_token()
    assert raw1 != raw2 and len(raw1) >= 40
    assert h1 == hash_refresh_token(raw1) and len(h1) == 64
    assert raw1 not in h1
