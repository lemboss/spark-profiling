"""Дерево запроса с сериализацией в Spark SQL."""

from typing import Protocol, final

from sqlglot import exp

from immutable import immutable


class AST(Protocol):
    """Контракт неизменяемого дерева запроса."""

    def sql(self) -> str: ...


@final
@immutable
class SparkAST:
    """SQLGlot expression с сериализацией в диалекте Spark."""

    _tree: exp.Expression

    def __post_init__(self) -> None:
        object.__setattr__(self, "_tree", self._tree.copy())

    def sql(self) -> str:
        return self._tree.sql(dialect="spark", pretty=True)
