"""
Agronom javobi → o'sha chatga xabar + foydalanuvchiga bildirishnoma.

Qachon: agronom botda javob berganda (DiagnosisRepository.save_review), O'SHA tranzaksiyada.
Javob saqlansa — chat xabari va bildirishnoma ham saqlanadi; biri yozilib, biri yo'qolib qolmaydi.

Xabar matnini AI emas, SHABLON yozadi: agronom so'zlari AI tomonidan qayta yozilmaydi (so'zma-so'z).
Keyingi savollarga AI o'zi javob beradi — agronom xulosasini kontekstda ko'radi (findings / prompt).
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    Conversation,
    Diagnosis,
    Message,
    MessageRole,
    MessageStatus,
    Notification,
    NotificationKind,
)
from app.domain.labels import NOT_TOMATO_LEAF, UNDETERMINED, UNKNOWN_DISEASE, label_name
from app.knowledge.cards import DISCLAIMER

HEADER = "👨‍🌾 Agronom javobi"
NOTIFICATION_MAX = 200

RETAKE = {
    NOT_TOMATO_LEAF: ("Yuborilgan rasm pomidor bargiga o'xshamaydi. Iltimos, bitta pomidor bargini yorug' joyda, "
                      "oddiy fonda yaqindan suratga olib qayta yuboring."),
    UNDETERMINED: ("Rasmdan kasallikni aniq aniqlab bo'lmadi. Bargni yaqinroqdan, yorug' joyda, oddiy fonda "
                   "qayta suratga olib yuboring."),
}


def reply_text(d: Diagnosis) -> str:
    """Agronom xulosasi → chatdagi xabar matni."""
    label = d.agronomist_label
    lines = [f"{HEADER}:"]
    if label in RETAKE:
        lines.append(RETAKE[label])
    elif label == UNKNOWN_DISEASE and d.proposal is not None:
        p = d.proposal
        lines += [f"Bu ro'yxatimizda yo'q kasallik — {p.name}.", p.description.strip(),
                  f"Davolash: {p.treatment.strip()}"]
    else:
        lines.append(f"Xulosa — {label_name(label)}.")
    if d.agronomist_answer:
        lines.append(f"Izoh: {d.agronomist_answer.strip()}")
    if label == UNKNOWN_DISEASE:
        lines.append(DISCLAIMER)
    return "\n".join(lines)


def notification_text(d: Diagnosis) -> str:
    label = d.agronomist_label
    if label == UNKNOWN_DISEASE and d.proposal is not None:
        what = d.proposal.name
    elif label in RETAKE:
        what = "rasmni qayta yuborish kerak"
    else:
        what = label_name(label)
    text = f"Agronom rasmingizga javob berdi: {what}"
    return text if len(text) <= NOTIFICATION_MAX else text[:NOTIFICATION_MAX - 1] + "…"


async def post_review(session: AsyncSession, d: Diagnosis) -> list[Message]:
    """
    Tashxis qaysi suhbat(lar)da yuborilgan bo'lsa — o'sha yerga agronom xabari va bildirishnoma.
    Commit QILMAYDI: chaqiruvchi (save_review) hammasini bitta tranzaksiyada saqlaydi.
    Rasm chatdan tashqari yuborilgan bo'lsa (yoki suhbat o'chirilgan) — hech narsa qilmaydi.
    """
    rows = await session.execute(
        select(Conversation)
        .join(Message, Message.conversation_id == Conversation.id)
        .where(Message.diagnosis_id == d.id, Message.role == MessageRole.USER.value)
        .distinct())
    now = datetime.now(timezone.utc)
    posted = []
    for conv in rows.scalars():
        msg = Message(conversation_id=conv.id, role=MessageRole.AGRONOMIST.value, content=reply_text(d),
                      status=MessageStatus.COMPLETE.value, diagnosis_id=d.id, created_at=now)
        session.add(msg)
        await session.flush()                      # msg.id kerak (bildirishnoma unga havola qiladi)
        session.add(Notification(user_id=conv.user_id, kind=NotificationKind.AGRONOMIST_REPLY.value,
                                 text=notification_text(d), conversation_id=conv.id, message_id=msg.id,
                                 created_at=now))
        conv.updated_at = now                      # suhbat ro'yxatda tepaga chiqadi
        posted.append(msg)
    return posted
