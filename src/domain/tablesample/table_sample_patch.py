"""Добавляет TABLESAMPLE к таблице исходного запроса кеша."""

from typing import final

from sqlglot import exp, parse_one

from domain.ast import AST, SparkAST
from domain.tablesample.table_sample_percent import TableSamplePercent
from immutable import immutable


@final
@immutable
class TableSamplePatch:
    """Хранит AST кеша и процент выборки."""

    _source: AST
    _percent: TableSamplePercent

    def ast(self) -> AST:
        tree = parse_one(self._source.sql(), read="spark")
        expression = tree.args.get("expression")
        if tree.key != "cache" or expression is None or expression.key != "select":
            raise TypeError("Ожидался CACHE TABLE с запросом SELECT")
        sources = tuple(expression.find_all(exp.Table))
        if len(sources) != 1:
            raise ValueError("Запрос должен содержать ровно один исходный источник")
        source = sources[0]
        if source.args.get("sample") is not None:
            raise ValueError("Исходная таблица уже содержит TABLESAMPLE")
        source.set(
            "sample",
            exp.TableSample(
                percent=exp.Literal.number(format(self._percent.value(), "g"))
            ),
        )
        return SparkAST(tree)
