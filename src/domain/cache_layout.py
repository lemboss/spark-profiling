"""Формирует SQL-команды управления кешированной таблицей."""

from typing import final

from sqlglot import exp

from domain.ast import AST, SparkAST
from domain.partitions.partition import Partition
from domain.sql_identifier import SqlIdentifier
from domain.table import Table
from immutable import immutable


@final
@immutable
class CacheLayout:
    """Хранит таблицу и имя её кеша."""

    _table: Table
    _name: SqlIdentifier

    def __post_init__(self) -> None:
        if not self._table.attributes:
            raise ValueError("Список атрибутов кеша пуст")

    def name(self) -> SqlIdentifier:
        return self._name

    def partitioned(self) -> bool:
        return self._table.partitions.partitioned()

    def partition(self) -> Partition:
        return self._table.partitions.selection()

    def ast(self) -> AST:
        query = exp.Select(
            expressions=[
                exp.Column(this=exp.to_identifier(attribute.sql()))
                for attribute in self._table.attributes
            ],
            from_=exp.From(
                this=exp.Table(
                    this=exp.to_identifier(self._table.name.sql()),
                    db=exp.to_identifier(self._table.schema.sql()),
                )
            ),
        )
        tree = exp.Cache(
            this=exp.Table(this=exp.to_identifier(self._name.sql())),
            expression=query,
        )
        return SparkAST(tree)

    def drop(self) -> AST:
        tree = exp.Uncache(
            this=exp.Table(this=exp.to_identifier(self._name.sql())), exists=True
        )
        return SparkAST(tree)
