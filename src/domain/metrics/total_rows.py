"""Считает количество строк таблицы атрибута."""

from typing import final

from sqlglot import exp

from domain.ast import AST, SparkAST
from domain.attribute import Attribute
from immutable import immutable


@final
@immutable
class TotalRows:
    """Создаёт SQL AST количества строк таблицы атрибута."""

    attribute: Attribute

    def is_allowed(self) -> bool:
        return True

    def name(self) -> str:
        return "total_rows"

    def ast(self) -> AST:
        table = self.attribute.table
        return SparkAST(
            exp.select(exp.alias_(exp.Count(this=exp.Star()), "TOTAL_ROWS")).from_(
                exp.Table(
                    this=exp.to_identifier(table.name.sql()),
                    db=exp.to_identifier(table.schema.sql()),
                )
            )
        )
