"""
Agronom tsikli: tashxis → Telegram'ga xabar → agronom javobi → foydalanuvchi ko'radi.

Telegram o'rniga soxta yuboruvchi (FakeSender) ishlatiladi — u xabarlarni ro'yxatga yozib boradi.
Telegram'ning haqiqiy serveriga hech narsa yuborilmaydi.
"""

import asyncio
import uuid

import pytest

from app.bot.notifier import ReviewNotifier
from app.bot.review_flow import ReviewFlow, ReviewTarget, SubmitResult
from app.db.models import Diagnosis, DiagnosisImage, DiagnosisStatusDB
from app.db.session import make_session_factory
from app.domain.review import NewDiseaseInput, ReviewInput
from app.repositories.diagnosis_repo import DiagnosisRepository
from app.storage.local import LocalImageStorage

pytestmark = pytest.mark.anyio

AGRONOMISTS = {111, 222}


class FakeSender:
    def __init__(self, fail_times: int = 0):
        self.sent: list[tuple[int, uuid.UUID, list[bytes]]] = []
        self.fail_times = fail_times

    async def send_review_request(self, chat_id, diagnosis, images):
        if self.fail_times:
            self.fail_times -= 1
            raise ConnectionError("Telegram ishlamayapti")
        self.sent.append((chat_id, diagnosis.id, images))


@pytest.fixture
def factory(engine):
    return make_session_factory(engine)


@pytest.fixture
def storage(tmp_path):
    return LocalImageStorage(tmp_path / "storage")


async def add_diagnosis(factory, storage, status=DiagnosisStatusDB.PENDING_REVIEW) -> uuid.UUID:
    did = uuid.uuid4()
    path = storage.save(did, 0, b"barg-rasmi", "a.jpg")
    d = Diagnosis(id=did, status=status.value, model_name="m", predicted_class="tomato_late_blight",
                  confidence=0.4, top=[{"disease_id": "tomato_late_blight", "probability": 0.4}],
                  review_reasons=["low_confidence"])
    img = DiagnosisImage(position=0, storage_path=path, predicted_class="tomato_late_blight",
                         confidence=0.4, quality={})
    async with factory() as s:
        await DiagnosisRepository(s).add(d, [img])
    return did


async def get(factory, did) -> Diagnosis:
    async with factory() as s:
        return await DiagnosisRepository(s).get(did)


# ───────────────────────── notifier (outbox) ─────────────────────────

async def test_pending_diagnosis_is_sent_to_every_agronomist_with_photos(factory, storage):
    did = await add_diagnosis(factory, storage)
    sender = FakeSender()

    sent = await ReviewNotifier(factory, sender, storage, AGRONOMISTS).run_once()

    assert sent == 1
    assert {chat for chat, _, _ in sender.sent} == AGRONOMISTS
    assert all(images == [b"barg-rasmi"] for _, _, images in sender.sent)
    assert (await get(factory, did)).notified_at is not None


async def test_each_request_is_sent_only_once(factory, storage):
    await add_diagnosis(factory, storage)
    sender = FakeSender()
    notifier = ReviewNotifier(factory, sender, storage, AGRONOMISTS)

    await notifier.run_once()
    assert await notifier.run_once() == 0
    assert len(sender.sent) == len(AGRONOMISTS)


async def test_confident_diagnoses_are_not_sent(factory, storage):
    await add_diagnosis(factory, storage, status=DiagnosisStatusDB.DIAGNOSED)
    sender = FakeSender()
    assert await ReviewNotifier(factory, sender, storage, AGRONOMISTS).run_once() == 0
    assert sender.sent == []


async def test_telegram_failure_is_retried_later(factory, storage):
    """Outbox'ning asosiy foydasi: Telegram vaqtincha ishlamasa, so'rov yo'qolmaydi."""
    did = await add_diagnosis(factory, storage)
    sender = FakeSender(fail_times=1)
    notifier = ReviewNotifier(factory, sender, storage, {111})

    assert await notifier.run_once() == 0                     # 1-urinish: xato
    assert (await get(factory, did)).notified_at is None      # belgilanmadi

    assert await notifier.run_once() == 1                     # 2-urinish: muvaffaqiyat
    assert (await get(factory, did)).notified_at is not None


# ───────────────────────── agronom javobi ─────────────────────────

NEW = NewDiseaseInput("Pomidor kuyasi", "Barg ichida oqish yo'llar, keyin barg quriydi.",
                      "Feromon tutqichlar, insektitsid bilan ishlov.")


def review(*labels, **kw) -> ReviewInput:
    return ReviewInput(image_labels=list(labels), reviewer_id=111, **kw)


async def test_target_returns_model_labels(factory, storage):
    did = await add_diagnosis(factory, storage)
    target = await ReviewFlow(factory).target(did)
    assert target == ReviewTarget(did, ["tomato_late_blight"])


async def test_target_for_reviewed_or_missing(factory, storage):
    flow = ReviewFlow(factory)
    did = await add_diagnosis(factory, storage)
    await flow.submit(did, review("tomato_late_blight"))
    assert await flow.target(did) == SubmitResult.ALREADY_REVIEWED
    assert await flow.target(uuid.uuid4()) == SubmitResult.NOT_FOUND


async def test_submit_saves_labels_note_and_reviewer(factory, storage):
    did = await add_diagnosis(factory, storage)
    result = await ReviewFlow(factory).submit(did, review("tomato_late_blight", note="Nam havo sabab."))

    assert result == SubmitResult.SAVED
    d = await get(factory, did)
    assert d.status == "reviewed"
    assert d.agronomist_label == "tomato_late_blight"
    assert d.images[0].agronomist_label == "tomato_late_blight"
    assert d.agronomist_answer == "Nam havo sabab."
    assert d.reviewed_by == 111


async def test_submit_new_disease(factory, storage):
    did = await add_diagnosis(factory, storage)
    assert await ReviewFlow(factory).submit(did, review("unknown_disease", new_disease=NEW)) == \
        SubmitResult.SAVED
    assert (await get(factory, did)).proposal.name == "Pomidor kuyasi"


@pytest.mark.parametrize("rev,expected", [
    (review("tomato_nonexistent"), SubmitResult.BAD_LABEL),
    (review("tomato_healthy", "tomato_healthy"), SubmitResult.WRONG_IMAGE_COUNT),
    (review("tomato_healthy", note="x" * 501), SubmitResult.NOTE_TOO_LONG),
    (review("unknown_disease"), SubmitResult.NEW_DISEASE_REQUIRED),
    (review("unknown_disease", new_disease=NewDiseaseInput("Ku", "qisqa", "yo'q")),
     SubmitResult.NEW_DISEASE_INCOMPLETE),
])
async def test_submit_validation(factory, storage, rev, expected):
    did = await add_diagnosis(factory, storage)
    assert await ReviewFlow(factory).submit(did, rev) == expected
    assert (await get(factory, did)).status == "pending_review"     # hech narsa saqlanmadi


async def test_submit_twice_keeps_first_answer(factory, storage):
    did = await add_diagnosis(factory, storage)
    flow = ReviewFlow(factory)
    await flow.submit(did, review("tomato_late_blight"))
    assert await flow.submit(did, review("tomato_healthy")) == SubmitResult.ALREADY_REVIEWED
    assert (await get(factory, did)).agronomist_label == "tomato_late_blight"


async def test_two_agronomists_at_the_same_time_only_first_wins(factory, storage, engine):
    """
    Ikki agronom (yoki "Yuborish" ikki marta tez bosilsa) BIR VAQTDA javob beradi.
    Qulfsiz ikkalasi ham "saqlandi" deb javob olardi, bazada esa oxirgisi qolardi.
    To'g'risi: bittasi saqlanadi, ikkinchisi "allaqachon javob berilgan" oladi.
    """
    if engine.dialect.name != "postgresql":
        pytest.skip("Qator qulfi (SELECT ... FOR UPDATE) faqat PostgreSQL'da tekshiriladi")
    did = await add_diagnosis(factory, storage)
    flow = ReviewFlow(factory)

    results = await asyncio.gather(
        flow.submit(did, ReviewInput(["tomato_late_blight"], note="A", reviewer_id=111)),
        flow.submit(did, ReviewInput(["tomato_healthy"], note="B", reviewer_id=222)),
    )

    assert sorted(r.value for r in results) == ["already_reviewed", "saved"]
    winner = "A" if results[0] == SubmitResult.SAVED else "B"
    assert (await get(factory, did)).agronomist_answer == winner    # g'olibning javobi buzilmagan


async def test_submit_unknown_diagnosis(factory):
    assert await ReviewFlow(factory).submit(uuid.uuid4(), review("tomato_healthy")) == \
        SubmitResult.NOT_FOUND


async def test_pending_count(factory, storage):
    await add_diagnosis(factory, storage)
    await add_diagnosis(factory, storage)
    await add_diagnosis(factory, storage, status=DiagnosisStatusDB.DIAGNOSED)
    assert await ReviewFlow(factory).pending_count() == 2
