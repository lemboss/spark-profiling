from dataclasses import FrozenInstanceError

import pytest
from sqlglot import exp, parse_one

from domain.attribute import Attribute, AttributeMetadata
from domain.metrics.total_rows import TotalRows
from domain.partitions.partition_value import ExplicitPartitionValue
from domain.partitions.partitions import Partitions
from domain.sql_identifier import SqlIdentifier
from domain.table import Table


def attribute(name: str, data_type: str, is_pk: bool, is_system: bool) -> Attribute:
    identifier = SqlIdentifier(name)
    return Attribute(
        Table(
            SqlIdentifier("sales"),
            SqlIdentifier("orders"),
            (identifier,),
            Partitions((), ExplicitPartitionValue("unused")),
        ),
        AttributeMetadata(identifier, data_type, is_pk, is_system),
    )


def test_total_rows_allows_any_attribute():
    metric = TotalRows(attribute("CTL_order_id", "BOOLEAN", True, True))

    assert metric.is_allowed(), "TotalRows rejected an attribute"


def test_total_rows_builds_count_for_attribute_table():
    metric = TotalRows(attribute("amount", "DECIMAL(12, 2)", False, False))

    assert metric.ast().sql() == (
        "SELECT\n  COUNT(*) AS TOTAL_ROWS\nFROM sales.orders"
    ), "TotalRows generated an unexpected Spark query"


def test_total_rows_ast_reads_one_source():
    metric = TotalRows(attribute("amount", "BIGINT", False, False))

    assert (
        len(list(parse_one(metric.ast().sql(), read="spark").find_all(exp.Table))) == 1
    ), "TotalRows read multiple sources"


def test_total_rows_has_metric_name():
    metric = TotalRows(attribute("amount", "BIGINT", False, False))

    assert metric.name() == "total_rows", "TotalRows returned an unexpected name"


def test_total_rows_is_immutable():
    metric = TotalRows(attribute("amount", "BIGINT", False, False))

    with pytest.raises(FrozenInstanceError):
        metric.attribute = attribute("other", "STRING", False, False)
