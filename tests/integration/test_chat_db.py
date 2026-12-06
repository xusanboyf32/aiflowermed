"""
Chat jadvallari: bazaning o'zi qo'riqlaydigan qoidalar.
(SQLite'da ham ishlaydi — session.py tashqi kalitlarni yoqadi.)
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.db.models import (
    Conversation,
    Diagnosis,
    Message,
    MessageRole,
    MessageStatus,
    User,
)

pytestmark = pytest.mark.anyio


async def add_user(session, username="ali") -> User:
    user = User(username=username, password_hash="h")
    session.add(user)
    await session.commit()
    return user


async def add_conversation(session, user, title="Pomidor barglari sarg'aydi") -> Conversation:
    conv = Conversation(user_id=user.id, title=title)
    session.add(conv)
    await session.commit()
    return conv


def msg(conv, role=MessageRole.USER, content="Salom", **kw) -> Message:
    return Message(conversation_id=conv.id, role=role.value, content=content, **kw)


async def messages_of(session, conv) -> list[Message]:
    result = await session.execute(
        select(Message).where(Message.conversation_id == conv.id).order_by(Message.created_at))
    return list(result.scalars())


async def test_conversation_with_messages(session):
    conv = await add_conversation(session, await add_user(session))
    t0 = datetime.now(timezone.utc)
    session.add_all([
        msg(conv, MessageRole.USER, "Barglarda qora dog'lar bor", created_at=t0),
        msg(conv, MessageRole.ASSISTANT, "Bu fitoftoroz bo'lishi mumkin...", created_at=t0 + timedelta(seconds=2),
            provider="gemini", model="gemini-flash", input_tokens=850, output_tokens=210, latency_ms=1400),
    ])
    await session.commit()

    first, second = await messages_of(session, conv)
    assert (first.role, second.role) == ("user", "assistant")
    assert first.status == MessageStatus.COMPLETE.value                  # sukut bo'yicha
    assert second.output_tokens == 210


async def test_deleting_conversation_deletes_messages(session):
    """Kelishuv: suhbat o'chirilsa — bazadan butunlay, xabarlari bilan."""
    conv = await add_conversation(session, await add_user(session))
    session.add_all([msg(conv), msg(conv, MessageRole.ASSISTANT, "Javob")])
    await session.commit()

    await session.delete(conv)
    await session.commit()
    assert (await session.execute(select(Message))).scalars().all() == []


async def test_deleting_user_deletes_conversations(session):
    user = await add_user(session)
    conv = await add_conversation(session, user)
    session.add(msg(conv))
    await session.commit()

    await session.delete(user)
    await session.commit()
    assert (await session.execute(select(Conversation))).scalars().all() == []
    assert (await session.execute(select(Message))).scalars().all() == []


async def test_deleting_diagnosis_keeps_message(session):
    """Tashxis o'chirilsa — chatdagi xabar qoladi, faqat havola bo'shaydi."""
    conv = await add_conversation(session, await add_user(session))
    d = Diagnosis(status="diagnosed", model_name="m", predicted_class="tomato_healthy", confidence=0.9, top=[])
    session.add(d)
    await session.commit()
    session.add(msg(conv, content="📎 rasm", diagnosis_id=d.id))
    await session.commit()

    # SQL darajasida o'chiramiz — aynan BAZANING "ON DELETE SET NULL" qoidasini tekshirish uchun
    await session.execute(delete(Diagnosis).where(Diagnosis.id == d.id))
    await session.commit()
    m = (await session.execute(select(Message).execution_options(populate_existing=True))).scalar_one()
    assert m.diagnosis_id is None
    assert m.content == "📎 rasm"


@pytest.mark.parametrize("field,value", [("role", "hacker"), ("status", "deleted")])
async def test_database_rejects_unknown_role_or_status(session, field, value):
    """Kodda xato bo'lsa ham, baza noto'g'ri qiymatni qabul qilmaydi (CHECK cheklovi)."""
    conv = await add_conversation(session, await add_user(session))
    m = msg(conv)
    setattr(m, field, value)
    session.add(m)
    with pytest.raises(IntegrityError):
        await session.commit()


async def test_message_needs_existing_conversation(session):
    session.add(Message(conversation_id=uuid.uuid4(), role="user", content="x"))
    with pytest.raises(IntegrityError):
        await session.commit()
