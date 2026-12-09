"""Считает самые частые и редкие значения одного атрибута."""

from typing import final

from sqlglot import exp

from domain.ast import AST, SparkAST
from domain.attribute import Attribute
from immutable import immutable


@final
@immutable
class Frequency:
    """Создаёт таблицу частот дискретного атрибута."""

    attribute: Attribute

    def is_allowed(self) -> bool:
        return (
            self.attribute.discrete()
            and not self.attribute.technical()
            and not self.attribute.identifier()
            and not self.attribute.dated()
        )

    def name(self) -> str:
        return "frequency"

    def ast(self) -> AST:
        if not self.is_allowed():
            raise ValueError(
                "Недопустимая метрика Frequency для атрибута "
                f"{self.attribute.table.sql()}.{self.attribute.sql()}"
            )
        frequencies = self._frequencies()
        ranks = self._ranks(frequencies)
        return SparkAST(self._query(ranks))

    def _frequencies(self) -> exp.Select:
        column = exp.column(self.attribute.sql())
        value = exp.Cast(this=column.copy(), to=exp.DataType.build("STRING"))
        return (
            exp.select(
                exp.alias_(value.copy(), "value"),
                exp.alias_(exp.Count(this=exp.Star()), "freq_count"),
            )
            .from_(
                exp.Table(
                    this=exp.to_identifier(self.attribute.table.name.sql()),
                    db=exp.to_identifier(self.attribute.table.schema.sql()),
                )
            )
            .where(
                exp.Not(
                    this=exp.Is(this=column.copy(), expression=exp.Null()),
                )
            )
            .group_by(column.copy(), value.copy())
        )

    def _ranks(self, frequencies: exp.Select) -> exp.Select:
        return exp.select(
            exp.column("value"),
            exp.column("freq_count"),
            exp.alias_(
                exp.Window(
                    this=exp.RowNumber(),
                    order=exp.Order(
                        expressions=[
                            exp.Ordered(
                                this=exp.column("freq_count"),
                                desc=False,
                                nulls_first=True,
                            ),
                            exp.Ordered(
                                this=exp.column("value"),
                                desc=False,
                                nulls_first=True,
                            ),
                        ]
                    ),
                ),
                "rn_asc",
            ),
            exp.alias_(
                exp.Window(
                    this=exp.RowNumber(),
                    order=exp.Order(
                        expressions=[
                            exp.Ordered(
                                this=exp.column("freq_count"),
                                desc=True,
                                nulls_first=False,
                            ),
                            exp.Ordered(
                                this=exp.column("value"),
                                desc=False,
                                nulls_first=True,
                            ),
                        ]
                    ),
                ),
                "rn_desc",
            ),
        ).from_(
            exp.Subquery(
                this=frequencies,
                alias=exp.TableAlias(this=exp.to_identifier("frequencies")),
            )
        )

    def _query(self, ranks: exp.Select) -> exp.Select:
        return (
            exp.select(
                exp.column("value"),
                exp.column("freq_count"),
                exp.column("rn_asc"),
                exp.column("rn_desc"),
            )
            .from_(
                exp.Subquery(
                    this=ranks,
                    alias=exp.TableAlias(this=exp.to_identifier("ranks")),
                )
            )
            .where(
                exp.or_(
                    exp.LTE(
                        this=exp.column("rn_asc"), expression=exp.Literal.number(20)
                    ),
                    exp.LTE(
                        this=exp.column("rn_desc"), expression=exp.Literal.number(20)
                    ),
                )
            )
            .order_by(
                exp.Ordered(
                    this=exp.column("freq_count"), desc=True, nulls_first=False
                ),
                exp.Ordered(this=exp.column("value"), desc=False, nulls_first=True),
            )
        )
