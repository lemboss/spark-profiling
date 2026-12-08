import pytest
from sqlglot import parse_one

from domain.ast import SparkAST
from domain.sql_identifier import SqlIdentifier
from domain.table_patch import TablePatch


def test_table_patch_replaces_one_table_without_mutating_source_ast():
    source = SparkAST(parse_one("SELECT id FROM sales.orders", read="spark"))
    patch = TablePatch(source, SqlIdentifier("cache_orders"))
    result = patch.ast()

    assert (result.sql(), source.sql()) == (
        "SELECT\n  id\nFROM cache_orders",
        "SELECT\n  id\nFROM sales.orders",
    ), "Table patch changed the result incorrectly or mutated its source"


@pytest.mark.parametrize("query", ["SELECT 1", "SELECT * FROM a JOIN b ON a.id = b.id"])
def test_table_patch_rejects_queries_without_exactly_one_table(query):
    with pytest.raises(ValueError) as error:
        TablePatch(
            SparkAST(parse_one(query, read="spark")), SqlIdentifier("cached")
        ).ast()

    assert "ровно одну таблицу" in str(
        error.value
    ), "Table patch error did not explain the table count"
