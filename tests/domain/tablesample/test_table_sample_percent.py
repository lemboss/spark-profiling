from dataclasses import FrozenInstanceError

import pytest

from domain.tablesample.table_sample_percent import TableSamplePercent


def test_table_sample_percent_decreases_by_half_ten_times():
    sample = TableSamplePercent()
    values = [sample.value()]
    for _ in range(9):
        sample = sample.decrease()
        values.append(sample.value())

    assert values == [
        1.0,
        0.5,
        0.25,
        0.125,
        0.0625,
        0.03125,
        0.015625,
        0.0078125,
        0.00390625,
        0.001953125,
    ], "Table sample percentages did not decrease by half"


def test_table_sample_percent_decrease_preserves_original():
    sample = TableSamplePercent()
    sample.decrease()

    assert sample.value() == 1.0, "Decreasing the sample changed the original value"


def test_table_sample_percent_cannot_be_mutated():
    sample = TableSamplePercent()

    with pytest.raises(FrozenInstanceError):
        sample._percent = 0.5
