from dataclasses import FrozenInstanceError

import pytest
from sqlglot import exp, parse_one

from domain.attribute import Attribute, AttributeMetadata
from domain.metrics.frequency import Frequency
from domain.partitions.partition_value import ExplicitPartitionValue
from domain.partitions.partitions import Partitions
from domain.sql_identifier import SqlIdentifier
from domain.table import Table
from domain.table_patch import TablePatch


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
        "STRING",
        "VARCHAR(40)",
        "CHAR",
        "CHARACTER",
        "TEXT",
        "CLOB",
        "TINYINT",
        "SMALLINT",
        "INT",
        "INTEGER",
        "BIGINT",
    ),
)
def test_frequency_allows_discrete_attributes(data_type: str):
    metric = Frequency(attribute("status", data_type))

    assert metric.is_allowed(), "Frequency rejected a discrete attribute"


@pytest.mark.parametrize(
    "source",
    (
        attribute("status", "DECIMAL"),
        attribute("status", "NUMERIC"),
        attribute("status", "FLOAT"),
        attribute("status", "DOUBLE"),
        attribute("status", "REAL"),
        attribute("status", "BOOLEAN"),
        attribute("status", "DATE"),
        attribute("status", "TIMESTAMP"),
        attribute("status", "STRING", is_pk=True),
        attribute("customer_id", "STRING"),
        attribute("CTL_status", "STRING", is_system=True),
        attribute("report_date", "STRING"),
        attribute("eventDttm", "BIGINT"),
    ),
)
def test_frequency_rejects_incompatible_attributes(source: Attribute):
    metric = Frequency(source)

    assert not metric.is_allowed(), "Frequency allowed an incompatible attribute"


def test_frequency_builds_expected_spark_sql():
    ast = Frequency(attribute("status", "STRING")).ast()

    assert ast.sql() == (
        "SELECT\n"
        "  value,\n"
        "  freq_count,\n"
        "  rn_asc,\n"
        "  rn_desc\n"
        "FROM (\n"
        "  SELECT\n"
        "    value,\n"
        "    freq_count,\n"
        "    ROW_NUMBER() OVER (ORDER BY freq_count ASC, value ASC) AS rn_asc,\n"
        "    ROW_NUMBER() OVER (ORDER BY freq_count DESC, value ASC) AS rn_desc\n"
        "  FROM (\n"
        "    SELECT\n"
        "      CAST(status AS STRING) AS value,\n"
        "      COUNT(*) AS freq_count\n"
        "    FROM sales.orders\n"
        "    WHERE\n"
        "      NOT status IS NULL\n"
        "    GROUP BY\n"
        "      status,\n"
        "      CAST(status AS STRING)\n"
        "  ) AS frequencies\n"
        ") AS ranks\n"
        "WHERE\n"
        "  rn_asc <= 20 OR rn_desc <= 20\n"
        "ORDER BY\n"
        "  freq_count DESC,\n"
        "  value ASC"
    ), "Frequency generated an unexpected Spark query"


def test_frequency_ast_reads_one_source():
    tree = parse_one(Frequency(attribute("status", "STRING")).ast().sql(), read="spark")

    assert len(list(tree.find_all(exp.Table))) == 1, "Frequency read multiple sources"


def test_frequency_ast_can_be_patched_to_cache():
    ast = Frequency(attribute("status", "STRING")).ast()
    patched = TablePatch(ast, SqlIdentifier("cache_orders")).ast()
    tables = tuple(
        table.sql(dialect="spark")
        for table in parse_one(patched.sql(), read="spark").find_all(exp.Table)
    )

    assert tables == ("cache_orders",), "Frequency did not patch its only source"


def test_frequency_has_metric_name():
    metric = Frequency(attribute("status", "STRING"))

    assert metric.name() == "frequency", "Frequency returned an unexpected name"


def test_frequency_ast_rejects_incompatible_attribute():
    metric = Frequency(attribute("amount", "DOUBLE"))

    with pytest.raises(
        ValueError,
        match=r"Недопустимая метрика Frequency для атрибута sales\.orders\.amount",
    ):
        metric.ast()


def test_frequency_is_immutable():
    metric = Frequency(attribute("status", "STRING"))

    with pytest.raises(FrozenInstanceError):
        metric.attribute = attribute("other", "STRING")
