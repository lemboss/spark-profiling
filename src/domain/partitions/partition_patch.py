"""Добавляет фильтр партиции в запрос кеширования."""

from typing import final

from sqlglot import exp, parse_one

from domain.ast import AST, SparkAST
from domain.partitions.partition import Partition
from immutable import immutable


@final
@immutable
class PartitionPatch:
    """Хранит AST кеширования и значение партиции."""

    _source: AST
    _partition: Partition

    def ast(self) -> AST:
        tree = parse_one(self._source.sql(), read="spark")
        query = tree.args.get("expression")
        if tree.key != "cache" or query is None or query.key != "select":
            raise TypeError("Ожидался CACHE TABLE с запросом SELECT")
        if query.args.get("where") is not None:
            raise ValueError("Запрос уже содержит WHERE")
        sources = tuple(query.find_all(exp.Table))
        if len(sources) != 1:
            raise ValueError("Запрос должен содержать ровно один исходный источник")
        query.set(
            "where",
            exp.Where(
                this=exp.EQ(
                    this=exp.Column(
                        this=exp.to_identifier(self._partition.column().sql())
                    ),
                    expression=exp.Literal.string(self._partition.value()),
                )
            ),
        )
        return SparkAST(tree)
