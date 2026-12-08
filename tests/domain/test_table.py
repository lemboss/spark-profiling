from dataclasses import FrozenInstanceError

import pytest

from domain.sql_identifier import SqlIdentifier
from domain.table import Table


def table() -> Table:
    return Table(
        SqlIdentifier("sales"),
        SqlIdentifier("orders"),
        (SqlIdentifier("amount"),),
        (),
    )


def test_table_returns_qualified_sql_name():
    assert table().sql() == "sales.orders", "table built an invalid SQL name"


def test_table_is_immutable():
    source = table()

    with pytest.raises(FrozenInstanceError):
        source.name = SqlIdentifier("changed")
