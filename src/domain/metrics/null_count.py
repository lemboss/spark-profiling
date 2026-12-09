"""Считает количество NULL в одном атрибуте."""

from typing import final

from sqlglot import exp

from domain.ast import AST, SparkAST
from domain.attribute import Attribute
from immutable import immutable


@final
@immutable
class NullCount:
    """Создаёт запрос количества NULL для атрибута."""

    attribute: Attribute

    def is_allowed(self) -> bool:
        return not self.attribute.technical()

    def name(self) -> str:
        return "null_count"

    def ast(self) -> AST:
        if not self.is_allowed():
            table = self.attribute.table
            raise ValueError(
                "Недопустимая метрика NullCount для атрибута "
                f"{table.sql()}.{self.attribute.sql()}"
            )
        column = exp.column(self.attribute.sql())
        condition = exp.Case(
            ifs=[
                exp.If(
                    this=exp.Is(this=column.copy(), expression=exp.Null()),
                    true=exp.Literal.number(1),
                )
            ],
            default=exp.Literal.number(0),
        )
        expression = exp.alias_(
            exp.Sum(this=condition),
            f"{self.attribute.sql().upper()}_NULL_COUNT",
        )
        source = exp.Table(
            this=exp.to_identifier(self.attribute.table.name.sql()),
            db=exp.to_identifier(self.attribute.table.schema.sql()),
        )
        return SparkAST(exp.select(expression).from_(source))
