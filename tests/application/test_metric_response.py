from dataclasses import FrozenInstanceError
from typing import final

import pytest

from application.metric_response import MetricResponse
from application.query_engine import QueryResultProtocol
from domain.ast import AST
from domain.attribute import Attribute, AttributeMetadata
from domain.metrics.metric import Metric
from domain.partitions.partition import Partition
from domain.partitions.partition_value import ExplicitPartitionValue
from domain.partitions.partitions import Partitions
from domain.sql_identifier import SqlIdentifier
from domain.table import Table
from domain.tablesample.table_sample_percent import TableSamplePercent


@final
class StubMetric:
    """Подменяет метрику для изолированной проверки ответа."""

    attribute: Attribute

    def __init__(self, attribute: Attribute) -> None:
        self.attribute = attribute

    def is_allowed(self) -> bool:
        return True

    def name(self) -> str:
        return "stub"

    def ast(self) -> AST:
        raise NotImplementedError


def metric() -> Metric:
    table = Table(
        SqlIdentifier("sales"),
        SqlIdentifier("orders"),
        (),
        Partitions((), ExplicitPartitionValue("unused")),
    )
    attribute = Attribute(
        table,
        AttributeMetadata(SqlIdentifier("amount"), "DECIMAL", False, False),
    )
    return StubMetric(attribute)


def test_response_inherits_query_result_protocol():
    assert (
        QueryResultProtocol in MetricResponse.__mro__
    ), "metric response did not inherit query result protocol"


def test_response_returns_scalar_value():
    response = MetricResponse(metric(), ("amount_sum",), ((17,),), TableSamplePercent())

    assert response.value() == 17, "scalar response did not return its value"


def test_response_returns_none_scalar_value():
    response = MetricResponse(
        metric(), ("amount_min",), ((None,),), TableSamplePercent()
    )

    assert response.value() is None, "response did not preserve a NULL scalar"


def test_response_rejects_composite_value():
    response = MetricResponse(
        metric(), ("p01", "p99"), ((1, 99),), TableSamplePercent()
    )

    with pytest.raises(ValueError, match="not scalar"):
        response.value()


def test_response_rejects_multiple_row_value():
    response = MetricResponse(metric(), ("value",), ((1,), (2,)), TableSamplePercent())

    with pytest.raises(ValueError, match="not scalar"):
        response.value()


def test_response_rejects_empty_row_value():
    response = MetricResponse(metric(), ("value",), (), TableSamplePercent())

    with pytest.raises(ValueError, match="not scalar"):
        response.value()


def test_response_rejects_empty_columns():
    with pytest.raises(ValueError, match="columns"):
        MetricResponse(metric(), (), (), TableSamplePercent())


def test_response_rejects_row_with_wrong_width():
    with pytest.raises(ValueError, match="width"):
        MetricResponse(metric(), ("left", "right"), ((1,),), TableSamplePercent())


def test_response_copies_input_collections():
    columns = ["value"]
    row = [17]
    rows = [row]
    response = MetricResponse(metric(), columns, rows, TableSamplePercent())
    columns.append("other")
    row[0] = 99
    rows.clear()

    assert response.value() == 17, "response retained mutable input collections"


def test_response_is_immutable():
    response = MetricResponse(metric(), ("value",), ((17,),), TableSamplePercent())

    with pytest.raises(FrozenInstanceError):
        response._rows = ()


def test_response_preserves_selection():
    response = MetricResponse(
        metric(),
        ("value",),
        ((17,),),
        Partition(SqlIdentifier("business_day"), "2024-01-02"),
    )

    assert response.selection() == Partition(
        SqlIdentifier("business_day"), "2024-01-02"
    ), "response did not preserve its selection"


def test_response_exposes_immutable_columns_and_rows():
    response = MetricResponse(
        metric(),
        ("value", "freq_count"),
        (("active", 17),),
        TableSamplePercent(),
    )

    assert (response.columns(), response.rows()) == (
        ("value", "freq_count"),
        (("active", 17),),
    ), "response did not expose its immutable tabular result"
