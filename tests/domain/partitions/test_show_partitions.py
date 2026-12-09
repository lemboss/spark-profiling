from domain.ast import AST
from domain.partitions.partition_value import ExplicitPartitionValue
from domain.partitions.partitions import Partitions
from domain.partitions.show_partitions import ShowPartitions
from domain.sql_identifier import SqlIdentifier
from domain.table import Table


def test_show_partitions_builds_qualified_spark_statement():
    source = ShowPartitions(
        Table(
            SqlIdentifier("sales"),
            SqlIdentifier("orders"),
            (SqlIdentifier("amount"),),
            Partitions((), ExplicitPartitionValue("unused")),
        )
    )
    ast: AST = source.ast()

    assert (
        ast.sql() == "SHOW PARTITIONS sales.orders"
    ), "Show partitions built an invalid Spark statement"
