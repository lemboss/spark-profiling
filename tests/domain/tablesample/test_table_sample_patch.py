import pytest
from sqlglot import parse_one

from domain.ast import SparkAST
from domain.tablesample.table_sample_patch import TableSamplePatch
from domain.tablesample.table_sample_percent import TableSamplePercent


def test_table_sample_patch_samples_the_source_table_and_preserves_input():
    source = SparkAST(
        parse_one("CACHE TABLE cached_orders AS SELECT * FROM db.orders", read="spark")
    )
    result = TableSamplePatch(source, TableSamplePercent()).ast()

    assert (result.sql(), source.sql()) == (
        "CACHE TABLE cached_orders AS\nSELECT\n  *\nFROM db.orders TABLESAMPLE (1 PERCENT)",
        "CACHE TABLE cached_orders AS\nSELECT\n  *\nFROM db.orders",
    ), "Table sample patch sampled the wrong table or mutated its input"


@pytest.mark.parametrize(
    "query",
    [
        "CACHE TABLE cached AS SELECT 1",
        "CACHE TABLE cached AS SELECT * FROM a JOIN b ON a.id = b.id",
    ],
)
def test_table_sample_patch_rejects_cache_queries_without_one_source(query):
    with pytest.raises(ValueError):
        TableSamplePatch(
            SparkAST(parse_one(query, read="spark")), TableSamplePercent()
        ).ast()


def test_table_sample_patch_rejects_source_with_existing_table_sample():
    source = SparkAST(
        parse_one(
            "CACHE TABLE cached AS SELECT * FROM db.orders TABLESAMPLE (10 PERCENT)",
            read="spark",
        )
    )

    with pytest.raises(ValueError):
        TableSamplePatch(source, TableSamplePercent()).ast()


def test_table_sample_patch_rejects_non_cache_ast():
    source = SparkAST(parse_one("SELECT * FROM db.orders", read="spark"))

    with pytest.raises(TypeError):
        TableSamplePatch(source, TableSamplePercent()).ast()
