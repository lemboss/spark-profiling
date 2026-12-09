from dataclasses import FrozenInstanceError
from datetime import date, timedelta

import pytest

from domain.partitions.partition_value import (
    ExplicitPartitionValue,
    YesterdayPartitionValue,
)


def test_yesterday_partition_value_returns_yesterday_in_iso_format():
    today = date.today()
    actual = YesterdayPartitionValue().value()

    assert actual in (
        (today - timedelta(days=1)).isoformat(),
        (date.today() - timedelta(days=1)).isoformat(),
    ), "yesterday value was not ISO formatted"


@pytest.mark.parametrize("value", ["", " ", "\t\n"])
def test_explicit_partition_value_rejects_blank_value(value):
    with pytest.raises(ValueError):
        ExplicitPartitionValue(value)


def test_explicit_partition_value_returns_original_value():
    source = ExplicitPartitionValue(" 2024-01-02 ")

    assert source.value() == " 2024-01-02 ", "explicit value was changed"


def test_explicit_partition_value_is_immutable():
    source = ExplicitPartitionValue("2024-01-02")

    with pytest.raises(FrozenInstanceError):
        source._value = "changed"
