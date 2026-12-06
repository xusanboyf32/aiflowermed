"""Suhbatlar API: CRUD, sahifalash (cursor), begona suhbatga kirish (IDOR)."""

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.db.models import Conversation, Message

URL = "/api/v1/conversations"
PASSWORD = "kuchli-parol-1"


def login(client, username: str) -> dict:
    """Ro'yxatdan o'tkazib, Authorization sarlavhasini qaytaradi."""
    client.post("/api/v1/auth/register", json={"username": username, "password": PASSWORD})
    token = client.post("/api/v1/auth/login", json={"username": username, "password": PASSWORD}).json()
    return {"Authorization": f"Bearer {token['access_token']}"}


@pytest.fixture
def ali(client):
    return client, login(client, "ali")


def add_messages(client, conversation_id: str, n: int) -> list[str]:
    """Bazaga to'g'ridan-to'g'ri n ta xabar (har biri 1 soniya keyin). Matnlari: "1", "2", ..."""
    t0 = datetime.now(timezone.utc) - timedelta(hours=1)

    async def _add():
        async with client.app.state.session_factory() as s:
            for i in range(n):
                s.add(Message(conversation_id=uuid.UUID(conversation_id), role="user" if i % 2 == 0 else "assistant",
                              content=str(i + 1), created_at=t0 + timedelta(seconds=i)))
            await s.commit()
    client.portal.call(_add)
    return [str(i + 1) for i in range(n)]


# ───────────────────────── yaratish ─────────────────────────

def test_create_default_title(ali):
    c, h = ali
    r = c.post(URL, headers=h, json={})
    assert r.status_code == 201
    assert r.json()["title"] == "Yangi suhbat"


def test_create_with_title_is_cleaned(ali):
    c, h = ali
    assert c.post(URL, headers=h, json={"title": "  Pomidor   barglari  "}).json()["title"] == "Pomidor barglari"


@pytest.mark.parametrize("title", ["x" * 121])
def test_create_title_too_long(ali, title):
    c, h = ali
    r = c.post(URL, headers=h, json={"title": title})
    assert r.status_code == 422
    assert r.json()["code"] == "invalid_title"


def test_everything_needs_login(client):
    some = uuid.uuid4()
    for method, path in [("post", URL), ("get", URL), ("get", f"{URL}/{some}"),
                         ("get", f"{URL}/{some}/messages"), ("patch", f"{URL}/{some}"), ("delete", f"{URL}/{some}")]:
        r = getattr(client, method)(path, **({"json": {"title": "x"}} if method in ("post", "patch") else {}))
        assert r.status_code == 401, (method, path)


# ───────────────────────── ro'yxat ─────────────────────────

def test_list_newest_first(ali):
    c, h = ali
    for t in ["birinchi", "ikkinchi", "uchinchi"]:
        c.post(URL, headers=h, json={"title": t})
    assert [x["title"] for x in c.get(URL, headers=h).json()["items"]] == ["uchinchi", "ikkinchi", "birinchi"]


def walk(c, h, url, limit) -> list[list[str]]:
    """Hamma sahifalarni o'qiydi; har sahifadagi nomlar/matnlar ro'yxati."""
    pages, cursor = [], None
    while True:
        params = {"limit": limit, **({"cursor": cursor} if cursor else {})}
        body = c.get(url, headers=h, params=params).json()
        items = body["items"] if "items" in body else body["messages"]["items"]
        pages.append([x.get("title") or x.get("content") for x in items])
        cursor = body.get("next_cursor")
        if not cursor:
            return pages


def test_pagination_has_no_gaps_or_duplicates(ali):
    c, h = ali
    for i in range(5):
        c.post(URL, headers=h, json={"title": f"s{i}"})
    pages = walk(c, h, URL, limit=2)
    assert [len(p) for p in pages] == [2, 2, 1]
    assert sum(pages, []) == ["s4", "s3", "s2", "s1", "s0"]


def test_pagination_survives_new_items(ali):
    """O'qish paytida yangi suhbat qo'shilsa — 2-sahifada takror ham, yo'qolgan ham bo'lmaydi."""
    c, h = ali
    for i in range(4):
        c.post(URL, headers=h, json={"title": f"s{i}"})
    first = c.get(URL, headers=h, params={"limit": 2}).json()
    c.post(URL, headers=h, json={"title": "yangi"})                     # shu payt qo'shildi
    second = c.get(URL, headers=h, params={"limit": 2, "cursor": first["next_cursor"]}).json()
    assert [x["title"] for x in first["items"] + second["items"]] == ["s3", "s2", "s1", "s0"]


def test_pagination_with_identical_timestamps(ali):
    """Bir xil vaqtdagi suhbatlar ham to'liq chiqadi (id bo'yicha ajratiladi)."""
    c, h = ali
    same = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
    user_id = uuid.UUID(c.get("/api/v1/auth/me", headers=h).json()["id"])

    async def _add():
        async with c.app.state.session_factory() as s:
            for i in range(5):
                s.add(Conversation(user_id=user_id, title=f"t{i}", created_at=same, updated_at=same))
            await s.commit()
    c.portal.call(_add)
    titles = sum(walk(c, h, URL, limit=2), [])
    assert sorted(titles) == [f"t{i}" for i in range(5)]


@pytest.mark.parametrize("cursor", ["buzilgan", "e30", "!!!"])
def test_bad_cursor(ali, cursor):
    c, h = ali
    r = c.get(URL, headers=h, params={"cursor": cursor})
    assert r.status_code == 422
    assert r.json()["code"] == "invalid_cursor"


# ───────────────────────── suhbat va xabarlar ─────────────────────────

def test_detail_shows_latest_messages_in_order(ali):
    c, h = ali
    conv = c.post(URL, headers=h, json={"title": "t"}).json()
    add_messages(c, conv["id"], 5)
    body = c.get(f"{URL}/{conv['id']}", headers=h, params={"limit": 3}).json()
    assert body["title"] == "t"
    assert [m["content"] for m in body["messages"]["items"]] == ["3", "4", "5"]   # oxirgi 3 ta, eskisi tepada
    assert body["messages"]["next_cursor"]


def test_older_messages_by_cursor(ali):
    c, h = ali
    conv = c.post(URL, headers=h, json={"title": "t"}).json()
    add_messages(c, conv["id"], 7)
    first = c.get(f"{URL}/{conv['id']}", headers=h, params={"limit": 3}).json()["messages"]
    older = c.get(f"{URL}/{conv['id']}/messages", headers=h,
                  params={"limit": 3, "cursor": first["next_cursor"]}).json()
    oldest = c.get(f"{URL}/{conv['id']}/messages", headers=h,
                   params={"limit": 3, "cursor": older["next_cursor"]}).json()
    assert [m["content"] for m in oldest["items"] + older["items"] + first["items"]] == list("1234567")
    assert oldest["next_cursor"] is None                                   # suhbat boshi


def test_empty_conversation(ali):
    c, h = ali
    conv = c.post(URL, headers=h, json={}).json()
    body = c.get(f"{URL}/{conv['id']}", headers=h).json()
    assert body["messages"] == {"items": [], "next_cursor": None}


def test_rename(ali):
    c, h = ali
    conv = c.post(URL, headers=h, json={}).json()
    r = c.patch(f"{URL}/{conv['id']}", headers=h, json={"title": " Fitoftoroz "})
    assert r.json()["title"] == "Fitoftoroz"
    assert c.patch(f"{URL}/{conv['id']}", headers=h, json={"title": "   "}).status_code == 422


def test_delete_removes_conversation_and_messages(ali):
    c, h = ali
    conv = c.post(URL, headers=h, json={}).json()
    add_messages(c, conv["id"], 3)
    assert c.delete(f"{URL}/{conv['id']}", headers=h).status_code == 204
    assert c.get(f"{URL}/{conv['id']}", headers=h).status_code == 404

    async def _count():
        from sqlalchemy import func, select
        async with c.app.state.session_factory() as s:
            return (await s.execute(select(func.count()).select_from(Message))).scalar_one()
    assert c.portal.call(_count) == 0                                      # bazadan butunlay


# ───────────────────────── begona suhbat (IDOR) ─────────────────────────

def test_cannot_touch_someone_elses_conversation(client):
    """Ali Valining suhbatini o'qiy, o'zgartira, o'chira olmaydi — va u borligini ham bilmaydi."""
    vali = login(client, "vali")
    conv = client.post(URL, headers=vali, json={"title": "Valining sirlari"}).json()
    add_messages(client, conv["id"], 2)
    ali = login(client, "ali")
    path = f"{URL}/{conv['id']}"

    responses = [client.get(path, headers=ali), client.get(f"{path}/messages", headers=ali),
                 client.patch(path, headers=ali, json={"title": "buzildi"}), client.delete(path, headers=ali)]
    missing = client.get(f"{URL}/{uuid.uuid4()}", headers=ali)

    for r in responses:
        assert r.status_code == 404
        assert r.json() == missing.json()                                  # "yo'q" bilan bir xil — farqi bilinmaydi
    assert client.get(URL, headers=ali).json()["items"] == []              # ro'yxatda ham ko'rinmaydi
    assert client.get(path, headers=vali).json()["title"] == "Valining sirlari"   # Valiniki buzilmadi


def test_invalid_id(ali):
    c, h = ali
    assert c.get(f"{URL}/123", headers=h).status_code == 422
