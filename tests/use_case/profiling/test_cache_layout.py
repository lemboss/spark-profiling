from dataclasses import FrozenInstanceError

import pytest

from domain.sql_identifier import SqlIdentifier
from domain.table import Table
from use_case.profiling.cache_layout import CacheLayout


def test_cache_layout_builds_cache_statement_with_attributes_in_order():
    layout = CacheLayout(
        Table(
            SqlIdentifier("sales"),
            SqlIdentifier("orders"),
            (SqlIdentifier("id"), SqlIdentifier("amount")),
            (),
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
            SqlIdentifier("sales"), SqlIdentifier("orders"), (SqlIdentifier("id"),), ()
        ),
        SqlIdentifier("cache_orders"),
    )

    assert (
        layout.drop().sql() == "UNCACHE TABLE IF EXISTS cache_orders"
    ), "Uncache statement omitted IF EXISTS"


def test_cache_layout_rejects_empty_attributes():
    with pytest.raises(ValueError) as error:
        CacheLayout(
            Table(SqlIdentifier("sales"), SqlIdentifier("orders"), (), ()),
            SqlIdentifier("cache_orders"),
        )

    assert "атрибутов" in str(
        error.value
    ), "Cache layout error did not explain the empty attribute list"


def test_cache_layout_is_immutable():
    layout = CacheLayout(
        Table(
            SqlIdentifier("sales"), SqlIdentifier("orders"), (SqlIdentifier("id"),), ()
        ),
        SqlIdentifier("cache_orders"),
    )

    with pytest.raises(FrozenInstanceError) as error:
        layout._name = SqlIdentifier("changed")

    assert "cannot assign" in str(error.value), "Cache layout allowed mutation"
