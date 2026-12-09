from dataclasses import FrozenInstanceError

import pytest

from domain.partitions.partition import Partition
from domain.sql_identifier import SqlIdentifier


def test_partition_returns_column_and_value():
    column = SqlIdentifier("business_day")
    source = Partition(column, "2024-01-02")

    assert (source.column(), source.value()) == (
        column,
        "2024-01-02",
    ), "partition changed its data"


def test_partition_is_immutable():
    source = Partition(SqlIdentifier("business_day"), "2024-01-02")

    with pytest.raises(FrozenInstanceError):
        source._value = "changed"
