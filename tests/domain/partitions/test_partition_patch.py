import pytest
from sqlglot import parse_one

from domain.ast import SparkAST
from domain.partitions.partition import Partition
from domain.partitions.partition_patch import PartitionPatch
from domain.sql_identifier import SqlIdentifier


def test_partition_patch_adds_escaped_partition_filter():
    source = SparkAST(
        parse_one(
            "CACHE TABLE cache_orders AS SELECT id FROM sales.orders", read="spark"
        )
    )
    patch = PartitionPatch(source, Partition(SqlIdentifier("country"), "O'Reilly"))

    assert (
        patch.ast().sql()
        == "CACHE TABLE cache_orders AS\nSELECT\n  id\nFROM sales.orders\nWHERE\n  country = 'O\\'Reilly'"
    ), "partition patch did not add an escaped filter"


def test_partition_patch_rejects_existing_where_clause():
    source = SparkAST(
        parse_one(
            "CACHE TABLE cache_orders AS SELECT id FROM sales.orders WHERE id > 0",
            read="spark",
        )
    )

    with pytest.raises(ValueError) as error:
        PartitionPatch(source, Partition(SqlIdentifier("country"), "RU")).ast()

    assert "WHERE" in str(
        error.value
    ), "partition patch error did not explain existing filter"


@pytest.mark.parametrize(
    "sql", ["SELECT id FROM sales.orders", "CACHE TABLE cache_orders"]
)
def test_partition_patch_rejects_invalid_cache_statement(sql):
    source = SparkAST(parse_one(sql, read="spark"))
    original = source.sql()

    with pytest.raises(TypeError):
        PartitionPatch(source, Partition(SqlIdentifier("country"), "RU")).ast()

    assert source.sql() == original, "invalid cache AST was mutated"
