"""
Klassifikatsiya metrikalari — faqat numpy, PyTorch'ga bog'liq emas.

Nega accuracy yetarli emas?
    Dataset'da tomato_yellow_leaf_curl_virus 5357 ta, tomato_mosaic_virus esa 373 ta.
    Model mozaikani umuman tanimasa ham, accuracy 97% chiqishi mumkin —
    chunki mozaika rasmlari juda kam. Macro F1 har bir toifaga TENG vazn beradi,
    shuning uchun kam uchraydigan kasallikdagi xato yashirinib qolmaydi.
"""

from __future__ import annotations

import numpy as np


def confusion_matrix(y_true: np.ndarray, y_pred: np.ndarray, num_classes: int) -> np.ndarray:
    """cm[i, j] = haqiqiy toifasi i bo'lgan, lekin model j deb aytgan rasmlar soni."""
    cm = np.zeros((num_classes, num_classes), dtype=np.int64)
    np.add.at(cm, (y_true, y_pred), 1)
    return cm


def per_class_metrics(cm: np.ndarray) -> dict[str, np.ndarray]:
    """
    precision — model "X" deganda, qanchasi haqiqatan X edi?
    recall    — haqiqiy X'larning qanchasini model topdi?
    f1        — ikkalasining muvozanati.
    """
    tp = np.diag(cm).astype(float)
    predicted = cm.sum(axis=0).astype(float)     # ustun yig'indisi: model shu toifani necha marta aytdi
    actual = cm.sum(axis=1).astype(float)        # qator yig'indisi: haqiqatda shu toifadan nechta bor

    precision = np.divide(tp, predicted, out=np.zeros_like(tp), where=predicted > 0)
    recall = np.divide(tp, actual, out=np.zeros_like(tp), where=actual > 0)
    denom = precision + recall
    f1 = np.divide(2 * precision * recall, denom, out=np.zeros_like(tp), where=denom > 0)

    return {"precision": precision, "recall": recall, "f1": f1, "support": actual}


def summarize(y_true, y_pred, class_names: list[str]) -> dict:
    """Bitta epoch natijasini JSON'ga yoziladigan ko'rinishga keltiradi."""
    y_true = np.asarray(y_true, dtype=np.int64)
    y_pred = np.asarray(y_pred, dtype=np.int64)
    cm = confusion_matrix(y_true, y_pred, len(class_names))
    m = per_class_metrics(cm)

    return {
        "accuracy": float((y_true == y_pred).mean()) if len(y_true) else 0.0,
        "macro_f1": float(m["f1"].mean()),
        "per_class": {
            name: {
                "precision": round(float(m["precision"][i]), 4),
                "recall": round(float(m["recall"][i]), 4),
                "f1": round(float(m["f1"][i]), 4),
                "support": int(m["support"][i]),
            }
            for i, name in enumerate(class_names)
        },
        "confusion_matrix": cm.tolist(),
    }
