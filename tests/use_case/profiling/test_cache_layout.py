from dataclasses import FrozenInstanceError

import pytest

from domain.partitions.partition import Partition
from domain.partitions.partition_value import ExplicitPartitionValue
from domain.partitions.partitions import Partitions
from domain.sql_identifier import SqlIdentifier
from domain.table import Table
from use_case.profiling.cache_layout import CacheLayout


def test_cache_layout_builds_cache_statement_with_attributes_in_order():
    layout = CacheLayout(
        Table(
            SqlIdentifier("sales"),
            SqlIdentifier("orders"),
            (SqlIdentifier("id"), SqlIdentifier("amount")),
            Partitions((), ExplicitPartitionValue("2024-01-02")),
        ),
        SqlIdentifier("cache_orders"),
    )

    assert (
        layout.ast().sql()
        == "CACHE TABLE cache_orders AS\nSELECT\n  id,\n  amount\nFROM sales.orders"
    ), "Cache statement did not preserve attribute order"


def test_cache_layout_builds_uncache_statement():
    layout = CacheLayout(
        Table(
            SqlIdentifier("sales"),
            SqlIdentifier("orders"),
            (SqlIdentifier("id"),),
            Partitions((), ExplicitPartitionValue("2024-01-02")),
        ),
        SqlIdentifier("cache_orders"),
    )

    assert (
        layout.drop().sql() == "UNCACHE TABLE IF EXISTS cache_orders"
    ), "Uncache statement omitted IF EXISTS"


def test_cache_layout_rejects_empty_attributes():
    with pytest.raises(ValueError) as error:
        CacheLayout(
            Table(
                SqlIdentifier("sales"),
                SqlIdentifier("orders"),
                (),
                Partitions((), ExplicitPartitionValue("2024-01-02")),
            ),
            SqlIdentifier("cache_orders"),
        )

    assert "атрибутов" in str(
        error.value
    ), "Cache layout error did not explain the empty attribute list"


def test_cache_layout_is_immutable():
    layout = CacheLayout(
        Table(
            SqlIdentifier("sales"),
            SqlIdentifier("orders"),
            (SqlIdentifier("id"),),
            Partitions((), ExplicitPartitionValue("2024-01-02")),
        ),
        SqlIdentifier("cache_orders"),
    )

    with pytest.raises(FrozenInstanceError) as error:
        layout._name = SqlIdentifier("changed")

    assert "cannot assign" in str(error.value), "Cache layout allowed mutation"


def test_cache_layout_delegates_partition_selection():
    column = SqlIdentifier("business_day")
    layout = CacheLayout(
        Table(
            SqlIdentifier("sales"),
            SqlIdentifier("orders"),
            (SqlIdentifier("id"),),
            Partitions((column,), ExplicitPartitionValue("2024-01-02")),
        ),
        SqlIdentifier("cache_orders"),
    )

    assert layout.partitioned() and layout.partition() == Partition(
        column, "2024-01-02"
    ), "cache layout did not delegate partition selection"
