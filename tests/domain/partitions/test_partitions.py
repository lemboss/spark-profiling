from dataclasses import FrozenInstanceError
from typing import final

import pytest

from domain.partitions.partition import Partition
from domain.partitions.partitions import Partitions
from domain.sql_identifier import SqlIdentifier


@final
class Value:
    """Считает обращения к фиксированному значению партиции."""

    def __init__(self, value: str):
        self._value = value
        self.calls = 0

    def value(self) -> str:
        self.calls += 1
        return self._value


@pytest.mark.parametrize(
    ("columns", "expected"),
    [
        (("created_month", "business_day"), "business_day"),
        (("CREATED_MONTH", "BUSINESS_DAY"), "BUSINESS_DAY"),
        (("created_year", "created_month"), "created_month"),
        (("business_day", "created_day"), "business_day"),
        (("created_year", "ordinary"), "created_year"),
        (("ordinary", "other"), "ordinary"),
    ],
)
def test_partitions_selection_uses_priority_and_input_order(columns, expected):
    partition_value = Value("2024-01-02")
    identifiers = tuple(SqlIdentifier(column) for column in columns)

    selected = Partitions(identifiers, partition_value).selection()

    assert selected.column() == SqlIdentifier(
        expected
    ), "selection chose the wrong partition column"


def test_partitions_selection_reads_value_once():
    partition_value = Value("2024-01-02")
    source = Partitions((SqlIdentifier("business_day"),), partition_value)

    source.selection()

    assert partition_value.calls == 1, "selection read partition value more than once"


def test_partitions_selection_returns_partition_with_value():
    partition_value = Value("2024-01-02")
    source = Partitions((SqlIdentifier("business_day"),), partition_value)

    selected = source.selection()

    assert selected == Partition(
        SqlIdentifier("business_day"), "2024-01-02"
    ), "selection returned invalid partition"


def test_partitions_rejects_empty_columns_on_selection():
    with pytest.raises(ValueError):
        Partitions((), Value("2024-01-02")).selection()


def test_partitions_rejects_missing_value():
    with pytest.raises(ValueError):
        Partitions((), None)


def test_partitions_returns_columns():
    columns = (SqlIdentifier("business_day"), SqlIdentifier("region"))

    assert (
        Partitions(columns, Value("2024-01-02")).columns() == columns
    ), "partition columns changed"


def test_partitions_reports_partitioned_columns():
    source = Partitions((SqlIdentifier("business_day"),), Value("2024-01-02"))

    assert source.partitioned(), "partitioned columns were not reported"


def test_partitions_reports_empty_columns():
    source = Partitions((), Value("2024-01-02"))

    assert not source.partitioned(), "empty columns were reported as partitioned"


def test_partitions_is_immutable():
    source = Partitions((SqlIdentifier("business_day"),), Value("2024-01-02"))

    with pytest.raises(FrozenInstanceError):
        source._columns = ()
