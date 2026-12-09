"""Считает число уникальных значений атрибута."""

from typing import final

from sqlglot import exp

from domain.ast import AST, SparkAST
from domain.attribute import Attribute
from immutable import immutable


@final
@immutable
class UniqueCount:
    """Создаёт SQL AST количества уникальных значений атрибута."""

    attribute: Attribute

    def is_allowed(self) -> bool:
        return not self.attribute.technical()

    def name(self) -> str:
        return "unique_count"

    def ast(self) -> AST:
        if not self.is_allowed():
            table = self.attribute.table
            raise ValueError(
                "Недопустимая метрика UniqueCount для атрибута "
                f"{table.sql()}.{self.attribute.sql()}"
            )
        name = self.attribute.sql()
        table = self.attribute.table
        column = exp.column(name)
        count = exp.Count(this=exp.Distinct(expressions=[column]))
        query = exp.select(exp.alias_(count, f"{name.upper()}_UNIQUE_COUNT"))
        query = query.from_(
            exp.Table(
                this=exp.to_identifier(table.name.sql()),
                db=exp.to_identifier(table.schema.sql()),
            )
        )
        return SparkAST(query)
