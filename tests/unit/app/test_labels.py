"""Bir nechta rasm belgisidan umumiy xulosa."""

import pytest

from app.domain.diseases import DISEASE_NAMES_UZ
from app.domain.labels import (
    HEALTHY,
    NOT_TOMATO_LEAF,
    SEVERITY,
    UNDETERMINED,
    UNKNOWN_DISEASE,
    overall_label,
)


@pytest.mark.parametrize("labels,expected", [
    (["tomato_late_blight"], "tomato_late_blight"),
    ([HEALTHY, "tomato_late_blight"], "tomato_late_blight"),             # kasal ustun
    (["tomato_spider_mites", "tomato_late_blight"], "tomato_late_blight"),  # eng xavflisi
    ([HEALTHY, UNKNOWN_DISEASE], UNKNOWN_DISEASE),
    (["tomato_early_blight", UNKNOWN_DISEASE], "tomato_early_blight"),
    ([HEALTHY, NOT_TOMATO_LEAF], HEALTHY),                                  # kitob rasmi e'tiborga olinmaydi
    ([NOT_TOMATO_LEAF, NOT_TOMATO_LEAF], NOT_TOMATO_LEAF),
    ([NOT_TOMATO_LEAF, UNDETERMINED], UNDETERMINED),
    ([UNDETERMINED], UNDETERMINED),
])
def test_overall_label(labels, expected):
    assert overall_label(labels) == expected


def test_every_disease_has_severity():
    """Yangi kasallik qo'shilsa-yu, xavflilik tartibiga kiritilmasa — test eslatadi."""
    assert set(SEVERITY) == set(DISEASE_NAMES_UZ) - {HEALTHY}


def test_empty_is_error():
    with pytest.raises(ValueError):
        overall_label([])
