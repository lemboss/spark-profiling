"""Считает семь перцентилей одного числового атрибута."""

from typing import final

from sqlglot import exp

from domain.ast import AST, SparkAST
from domain.attribute import Attribute
from immutable import immutable


@final
@immutable
class Percentiles:
    """Создаёт составной результат перцентилей числового атрибута."""

    attribute: Attribute

    def is_allowed(self) -> bool:
        return self.attribute.numeric() and not self.attribute.identifier()

    def name(self) -> str:
        return "percentiles"

    def ast(self) -> AST:
        if not self.is_allowed():
            raise ValueError(
                "Недопустимая метрика Percentiles для атрибута "
                f"{self.attribute.table.sql()}.{self.attribute.sql()}"
            )
        aggregate = self._aggregate()
        aliases = ("p01", "p05", "p25", "p50", "p75", "p95", "p99")
        query = exp.select(
            *(
                exp.alias_(
                    exp.Bracket(
                        this=exp.column("percentiles"),
                        expressions=[exp.Literal.number(index)],
                    ),
                    alias,
                )
                for index, alias in enumerate(aliases)
            )
        ).from_(
            exp.Subquery(
                this=aggregate,
                alias=exp.TableAlias(this=exp.to_identifier("values")),
            )
        )
        return SparkAST(query)

    def _aggregate(self) -> exp.Select:
        column: exp.Expression = exp.column(self.attribute.sql())
        if self.attribute.decimal():
            column = exp.Cast(this=column, to=exp.DataType.build("DOUBLE"))
        points = ("0.01", "0.05", "0.25", "0.5", "0.75", "0.95", "0.99")
        return exp.select(
            exp.alias_(
                exp.Anonymous(
                    this="PERCENTILE_APPROX",
                    expressions=[
                        column,
                        exp.Array(
                            expressions=[exp.Literal.number(point) for point in points]
                        ),
                    ],
                ),
                "percentiles",
            )
        ).from_(
            exp.Table(
                this=exp.to_identifier(self.attribute.table.name.sql()),
                db=exp.to_identifier(self.attribute.table.schema.sql()),
            )
        )
