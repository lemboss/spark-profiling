"""Заменяет таблицу в SQL-дереве запроса."""

from typing import final

from sqlglot import exp, parse_one

from domain.ast import AST, SparkAST
from domain.sql_identifier import SqlIdentifier
from immutable import immutable


@final
@immutable
class TablePatch:
    """Хранит исходный запрос и имя таблицы кеша."""

    _source: AST
    _cache: SqlIdentifier

    def ast(self) -> AST:
        tree = parse_one(self._source.sql(), read="spark")
        tables = tuple(tree.find_all(exp.Table))
        if len(tables) != 1:
            raise ValueError("Запрос должен содержать ровно одну таблицу")
        tables[0].replace(exp.Table(this=exp.to_identifier(self._cache.sql())))
        return SparkAST(tree)
