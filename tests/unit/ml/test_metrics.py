"""metrics.py uchun unit testlar — natijani qo'lda hisoblab tekshiramiz."""

import numpy as np
import pytest

from ml.training.metrics import confusion_matrix, per_class_metrics, summarize

CLASSES = ["a", "b", "c"]


def test_confusion_matrix_counts():
    y_true = np.array([0, 0, 1, 2, 2, 2])
    y_pred = np.array([0, 1, 1, 2, 2, 0])
    cm = confusion_matrix(y_true, y_pred, 3)

    assert cm.tolist() == [
        [1, 1, 0],   # haqiqiy "a": 1 tasi to'g'ri, 1 tasi "b" deb aytilgan
        [0, 1, 0],
        [1, 0, 2],   # haqiqiy "c": 2 tasi to'g'ri, 1 tasi "a" deb aytilgan
    ]


def test_perfect_predictions():
    y = [0, 1, 2, 2]
    s = summarize(y, y, CLASSES)
    assert s["accuracy"] == 1.0
    assert s["macro_f1"] == 1.0


def test_precision_recall_by_hand():
    # haqiqiy:  a a a b
    # taxmin:   a a b b
    s = summarize([0, 0, 0, 1], [0, 0, 1, 1], ["a", "b"])
    a, b = s["per_class"]["a"], s["per_class"]["b"]

    assert a["precision"] == 1.0                 # "a" degan 2 tasi ham haqiqatan a
    assert a["recall"] == pytest.approx(2 / 3, abs=1e-3)   # 3 ta a'dan 2 tasi topildi
    assert b["precision"] == 0.5                 # "b" degan 2 tadan 1 tasi haqiqatan b
    assert b["recall"] == 1.0


def test_macro_f1_exposes_ignored_rare_class():
    """
    Nega accuracy emas, macro F1: 99 ta "ko'p" va 1 ta "kam" rasm.
    Model hammasini "ko'p" desa — accuracy 99%, lekin kam toifa umuman topilmadi.
    """
    y_true = [0] * 99 + [1]
    y_pred = [0] * 100
    s = summarize(y_true, y_pred, ["kop", "kam"])

    assert s["accuracy"] == 0.99
    assert s["per_class"]["kam"]["recall"] == 0.0
    assert s["macro_f1"] < 0.51


def test_class_never_predicted_does_not_crash():
    m = per_class_metrics(np.array([[2, 0], [3, 0]]))
    assert m["precision"][1] == 0.0
    assert not np.isnan(m["f1"]).any()


def test_empty_input():
    s = summarize([], [], CLASSES)
    assert s["accuracy"] == 0.0
