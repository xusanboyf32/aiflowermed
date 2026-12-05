"""DiagnosisRepository — haqiqiy baza bilan (SQLite yoki PostgreSQL)."""

import uuid

import pytest

from app.db.models import Diagnosis, DiagnosisImage, DiagnosisStatusDB
from app.domain.review import NewDiseaseInput, ReviewInput
from app.repositories.diagnosis_repo import AlreadyReviewed, DiagnosisNotFound, DiagnosisRepository

pytestmark = pytest.mark.anyio


def make_diagnosis(status=DiagnosisStatusDB.PENDING_REVIEW, n_images=2) -> tuple[Diagnosis, list]:
    d = Diagnosis(
        status=status.value, model_name="tomato_leaf_v1",
        predicted_class="tomato_late_blight", confidence=0.45,
        top=[{"disease_id": "tomato_late_blight", "probability": 0.45},
             {"disease_id": "tomato_early_blight", "probability": 0.38}],
        review_reasons=["low_confidence"],
    )
    images = [DiagnosisImage(position=i, storage_path=f"diagnoses/x/{i}.jpg",
                             original_filename=f"barg{i}.jpg", predicted_class="tomato_late_blight",
                             confidence=0.45, quality={"sharpness": 120.5})
              for i in range(n_images)]
    return d, images


async def test_add_and_get(session):
    repo = DiagnosisRepository(session)
    d, imgs = make_diagnosis()
    saved = await repo.add(d, imgs)

    assert isinstance(saved.id, uuid.UUID)
    assert saved.created_at is not None

    session.expunge_all()                              # xotiradagi nusxani unutib, bazadan qayta o'qiymiz
    loaded = await repo.get(saved.id)
    assert loaded.predicted_class == "tomato_late_blight"
    assert loaded.top[1]["disease_id"] == "tomato_early_blight"     # JSON to'g'ri saqlangan
    assert [im.position for im in loaded.images] == [0, 1]           # rasmlar tartibi saqlangan
    assert loaded.images[0].quality == {"sharpness": 120.5}


async def test_ids_are_random_not_sequential(session):
    """Maxfiy havola: ID taxmin qilib bo'lmaydigan bo'lishi kerak."""
    repo = DiagnosisRepository(session)
    a = await repo.add(*make_diagnosis())
    b = await repo.add(*make_diagnosis())
    assert a.id != b.id
    assert a.id.version == 4                           # tasodifiy UUID


async def test_get_missing_raises(session):
    with pytest.raises(DiagnosisNotFound):
        await DiagnosisRepository(session).get(uuid.uuid4())


async def test_list_pending_only_returns_waiting_oldest_first(session):
    repo = DiagnosisRepository(session)
    first = await repo.add(*make_diagnosis())
    await repo.add(*make_diagnosis(status=DiagnosisStatusDB.DIAGNOSED))
    second = await repo.add(*make_diagnosis())

    pending = await repo.list_pending()
    assert [d.id for d in pending] == [first.id, second.id]


def review(*labels, note=None, **kw) -> ReviewInput:
    return ReviewInput(image_labels=list(labels), note=note, reviewer_id=111, **kw)


async def test_save_review(session):
    repo = DiagnosisRepository(session)
    d = await repo.add(*make_diagnosis())

    await repo.save_review(d.id, review("tomato_healthy", "tomato_late_blight",
                                        note="Pastki barglardan boshlangan."))

    session.expunge_all()
    loaded = await repo.get(d.id)
    assert loaded.status == DiagnosisStatusDB.REVIEWED.value
    assert [im.agronomist_label for im in loaded.images] == ["tomato_healthy", "tomato_late_blight"]
    assert loaded.agronomist_label == "tomato_late_blight"          # umumiy xulosa — eng xavflisi
    assert loaded.agronomist_answer == "Pastki barglardan boshlangan."
    assert loaded.reviewed_by == 111
    assert loaded.reviewed_at is not None
    assert loaded.proposal is None
    assert await repo.list_pending() == []             # endi kutilayotganlar ro'yxatida yo'q


async def test_save_review_with_new_disease(session):
    repo = DiagnosisRepository(session)
    d = await repo.add(*make_diagnosis(n_images=1))
    nd = NewDiseaseInput("Pomidor kuyasi", "Barg ichida oqish yo'llar, keyin quriydi.",
                         "Feromon tutqichlar, insektitsid.")

    await repo.save_review(d.id, review("unknown_disease", new_disease=nd))

    session.expunge_all()
    loaded = await repo.get(d.id)
    assert loaded.agronomist_label == "unknown_disease"
    assert loaded.proposal.name == "Pomidor kuyasi"
    assert loaded.proposal.reported_by == 111


async def test_labels_must_match_images(session):
    repo = DiagnosisRepository(session)
    d = await repo.add(*make_diagnosis(n_images=2))
    with pytest.raises(ValueError):
        await repo.save_review(d.id, review("tomato_healthy"))


async def test_cannot_review_twice(session):
    """Agronom adashib ikki marta javob yuborsa — birinchi javob o'chib ketmasligi kerak."""
    repo = DiagnosisRepository(session)
    d = await repo.add(*make_diagnosis(n_images=1))
    await repo.save_review(d.id, review("tomato_late_blight", note="birinchi javob"))

    with pytest.raises(AlreadyReviewed):
        await repo.save_review(d.id, review("tomato_healthy", note="ikkinchi javob"))

    session.expunge_all()
    assert (await repo.get(d.id)).agronomist_answer == "birinchi javob"


async def test_list_reviewed_for_training_export(session):
    repo = DiagnosisRepository(session)
    a = await repo.add(*make_diagnosis())
    await repo.add(*make_diagnosis())                  # javobsiz — eksportga kirmaydi
    await repo.save_review(a.id, review("tomato_septoria_leaf_spot", "tomato_septoria_leaf_spot"))

    reviewed = await repo.list_reviewed()
    assert [d.agronomist_label for d in reviewed] == ["tomato_septoria_leaf_spot"]
    assert len(reviewed[0].images) == 2
