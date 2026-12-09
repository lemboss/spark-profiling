from dataclasses import FrozenInstanceError

import pytest
from sqlglot import exp, parse_one

from domain.ast import AST
from domain.attribute import Attribute, AttributeMetadata
from domain.metrics.null_count import NullCount
from domain.partitions.partition_value import ExplicitPartitionValue
from domain.partitions.partitions import Partitions
from domain.sql_identifier import SqlIdentifier
from domain.table import Table


def attribute(name: str, is_pk: bool, is_system: bool) -> Attribute:
    identifier = SqlIdentifier(name)
    table = Table(
        SqlIdentifier("sales"),
        SqlIdentifier("orders"),
        (identifier,),
        Partitions((), ExplicitPartitionValue("unused")),
    )
    metadata = AttributeMetadata(identifier, "STRING", is_pk, is_system)
    return Attribute(table, metadata)


def test_null_count_allows_regular_attribute():
    metric = NullCount(attribute("amount", False, False))

    assert metric.is_allowed(), "NullCount rejected a regular attribute"


@pytest.mark.parametrize("name,is_pk", [("order_key", True), ("customer_id", False)])
def test_null_count_allows_identifiers(name: str, is_pk: bool):
    metric = NullCount(attribute(name, is_pk, False))

    assert metric.is_allowed(), "NullCount rejected an identifier attribute"


def test_null_count_rejects_system_attribute():
    metric = NullCount(attribute("amount", False, True))

    assert not metric.is_allowed(), "NullCount allowed a system attribute"


def test_null_count_rejects_ctl_prefix_case_insensitively():
    metric = NullCount(attribute("CTL_batch", False, False))

    assert not metric.is_allowed(), "NullCount allowed a ctl_ attribute"


def test_null_count_builds_expected_spark_sql():
    ast: AST = NullCount(attribute("amount", False, False)).ast()

    assert ast.sql() == (
        "SELECT\n  SUM(CASE WHEN amount IS NULL THEN 1 ELSE 0 END) AS AMOUNT_NULL_COUNT\n"
        "FROM sales.orders"
    ), "NullCount generated an unexpected Spark query"


def test_null_count_ast_reads_one_source():
    ast = NullCount(attribute("amount", False, False)).ast()
    tree = parse_one(ast.sql(), read="spark")

    assert (
        len(list(tree.find_all(exp.Table))) == 1
    ), "NullCount read other than one source"


def test_null_count_has_metric_name():
    metric = NullCount(attribute("amount", False, False))

    assert metric.name() == "null_count", "NullCount returned an unexpected name"


def test_null_count_ast_rejects_system_attribute():
    metric = NullCount(attribute("amount", False, True))

    with pytest.raises(
        ValueError,
        match=r"Недопустимая метрика NullCount для атрибута sales\.orders\.amount",
    ):
        metric.ast()


def test_null_count_is_immutable():
    metric = NullCount(attribute("amount", False, False))

    with pytest.raises(FrozenInstanceError):
        metric.attribute = attribute("other", False, False)
