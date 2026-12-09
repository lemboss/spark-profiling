from dataclasses import FrozenInstanceError

import pytest
from sqlglot import exp, parse_one

from domain.attribute import Attribute, AttributeMetadata
from domain.metrics.percentiles import Percentiles
from domain.partitions.partition_value import ExplicitPartitionValue
from domain.partitions.partitions import Partitions
from domain.sql_identifier import SqlIdentifier
from domain.table import Table


def attribute(
    name: str, data_type: str, is_pk: bool = False, is_system: bool = False
) -> Attribute:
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


@pytest.mark.parametrize(
    "data_type",
    (
        "TINYINT",
        "SMALLINT",
        "INT",
        "INTEGER",
        "BIGINT",
        "FLOAT",
        "DOUBLE",
        "REAL",
        "DECIMAL(12, 2)",
        "NUMERIC(18, 4)",
    ),
)
def test_percentiles_allows_numeric_attributes(data_type: str):
    metric = Percentiles(attribute("amount", data_type))

    assert metric.is_allowed(), "Percentiles rejected a numeric attribute"


def test_percentiles_allows_technical_numeric_attribute():
    metric = Percentiles(attribute("CTL_amount", "DECIMAL", is_system=True))

    assert metric.is_allowed(), "Percentiles rejected a technical numeric attribute"


@pytest.mark.parametrize(
    "source",
    (
        attribute("amount", "STRING"),
        attribute("amount", "BOOLEAN"),
        attribute("amount", "BIGINT", is_pk=True),
        attribute("customer_id", "BIGINT"),
    ),
)
def test_percentiles_rejects_incompatible_attributes(source: Attribute):
    metric = Percentiles(source)

    assert not metric.is_allowed(), "Percentiles allowed an incompatible attribute"


def test_percentiles_builds_expected_spark_sql():
    ast = Percentiles(attribute("amount", "DECIMAL(12, 2)")).ast()

    assert ast.sql() == (
        "SELECT\n"
        "  percentiles[0] AS p01,\n"
        "  percentiles[1] AS p05,\n"
        "  percentiles[2] AS p25,\n"
        "  percentiles[3] AS p50,\n"
        "  percentiles[4] AS p75,\n"
        "  percentiles[5] AS p95,\n"
        "  percentiles[6] AS p99\n"
        "FROM (\n"
        "  SELECT\n"
        "    PERCENTILE_APPROX(CAST(amount AS DOUBLE), ARRAY(0.01, 0.05, 0.25, 0.5, 0.75, 0.95, 0.99)) AS percentiles\n"
        "  FROM sales.orders\n"
        ") AS values"
    ), "Percentiles generated an unexpected Spark query"


def test_percentiles_keeps_non_decimal_numeric_value():
    sql = Percentiles(attribute("amount", "BIGINT")).ast().sql()

    assert "PERCENTILE_APPROX(amount," in sql, "Percentiles cast a non-decimal value"


def test_percentiles_ast_reads_one_source():
    tree = parse_one(
        Percentiles(attribute("amount", "DOUBLE")).ast().sql(), read="spark"
    )

    assert len(list(tree.find_all(exp.Table))) == 1, "Percentiles read multiple sources"


def test_percentiles_has_metric_name():
    metric = Percentiles(attribute("amount", "DOUBLE"))

    assert metric.name() == "percentiles", "Percentiles returned an unexpected name"


def test_percentiles_ast_rejects_incompatible_attribute():
    metric = Percentiles(attribute("amount", "STRING"))

    with pytest.raises(
        ValueError,
        match=r"Недопустимая метрика Percentiles для атрибута sales\.orders\.amount",
    ):
        metric.ast()


def test_percentiles_is_immutable():
    metric = Percentiles(attribute("amount", "DOUBLE"))

    with pytest.raises(FrozenInstanceError):
        metric.attribute = attribute("other", "DOUBLE")
