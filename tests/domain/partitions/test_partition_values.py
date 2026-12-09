import pytest

from domain.partitions.partition import Partition
from domain.partitions.partition_values import PartitionValues
from domain.sql_identifier import SqlIdentifier


@pytest.mark.parametrize(
    ("values", "column", "value"),
    (
        (
            (
                (
                    "part_2_day=2099-12-31/part_1_year=2026/"
                    "part_1_month=2026-12/part_1_day=2026-12-07"
                ),
                (
                    "part_2_day=1999-01-01/part_1_year=2026/"
                    "part_1_month=2026-12/part_1_day=2026-12-08"
                ),
            ),
            "part_1_day",
            "2026-12-08",
        ),
        (
            (
                "part_1_year=2026/part_1_month=2026-11",
                "part_1_year=2026/part_1_month=2026-12",
            ),
            "part_1_month",
            "2026-12",
        ),
        (("part_1_year=2025", "part_1_year=2026"), "part_1_year", "2026"),
    ),
)
def test_partition_values_return_latest_prioritized_partition(values, column, value):
    assert PartitionValues(values).latest() == Partition(
        SqlIdentifier(column), value
    ), "Partition values did not return the latest prioritized partition"


def test_partition_values_reject_missing_part_1_column():
    with pytest.raises(ValueError, match="part_1"):
        PartitionValues(("part_2_day=2026-12-09",)).latest()
