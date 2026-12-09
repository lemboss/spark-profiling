from dataclasses import FrozenInstanceError

import pytest
from sqlglot import exp, parse_one

from domain.attribute import Attribute, AttributeMetadata
from domain.metrics.unique_count import UniqueCount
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
    metadata = AttributeMetadata(identifier, "DECIMAL(12, 2)", is_pk, is_system)
    return Attribute(table, metadata)


def test_unique_count_allows_regular_attribute():
    metric = UniqueCount(attribute("amount", False, False))

    assert metric.is_allowed(), "regular attribute was rejected by UniqueCount"


@pytest.mark.parametrize("name,is_pk", [("code", True), ("customer_id", False)])
def test_unique_count_allows_identifiers(name, is_pk):
    metric = UniqueCount(attribute(name, is_pk, False))

    assert metric.is_allowed(), "identifier attribute was rejected by UniqueCount"


def test_unique_count_rejects_system_attribute():
    metric = UniqueCount(attribute("amount", False, True))

    assert not metric.is_allowed(), "system attribute was allowed by UniqueCount"


def test_unique_count_rejects_ctl_prefix_case_insensitively():
    metric = UniqueCount(attribute("CTL_batch", False, False))

    assert not metric.is_allowed(), "ctl_ attribute was allowed by UniqueCount"


def test_unique_count_builds_distinct_count_with_alias():
    metric = UniqueCount(attribute("amount", False, False))

    assert metric.ast().sql() == (
        "SELECT\n  COUNT(DISTINCT amount) AS AMOUNT_UNIQUE_COUNT\nFROM sales.orders"
    ), "UniqueCount generated incorrect Spark SQL"


def test_unique_count_ast_reads_one_source():
    metric = UniqueCount(attribute("amount", False, False))

    assert (
        len(list(parse_one(metric.ast().sql(), read="spark").find_all(exp.Table))) == 1
    ), "UniqueCount read multiple sources"


def test_unique_count_has_metric_name():
    metric = UniqueCount(attribute("amount", False, False))

    assert metric.name() == "unique_count", "UniqueCount returned an unexpected name"


def test_unique_count_rejects_ast_for_disallowed_attribute():
    metric = UniqueCount(attribute("amount", False, True))

    with pytest.raises(ValueError, match=r"UniqueCount.*sales\.orders\.amount"):
        metric.ast()


def test_unique_count_is_immutable():
    metric = UniqueCount(attribute("amount", False, False))

    with pytest.raises(FrozenInstanceError):
        metric.attribute = attribute("changed", False, False)
