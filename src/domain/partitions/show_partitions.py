"""Формирует SQL-команду просмотра партиций таблицы."""

from typing import final

from sqlglot import exp

from domain.ast import AST, SparkAST
from domain.table import Table
from immutable import immutable


@final
@immutable
class ShowPartitions:
    """Хранит таблицу для просмотра её партиций."""

    _table: Table

    def ast(self) -> AST:
        return SparkAST(
            exp.Command(
                this="SHOW",
                expression=exp.Literal.string(f"PARTITIONS {self._table.sql()}"),
            )
        )
