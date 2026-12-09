"""Направленная связь между атрибутами таблиц."""

from typing import final

from domain.sql_identifier import SqlIdentifier
from immutable import immutable


@final
@immutable
class Cardinality:
    """Хранит и распознаёт кардинальность дочерней стороны связи."""

    _cardinality: str

    def __post_init__(self) -> None:
        if self._cardinality not in ("1:1", "1:N"):
            raise ValueError(f"Недопустимая кардинальность: {self._cardinality!r}")

    def value(self) -> str:
        return self._cardinality

    def many(self) -> bool:
        return self._cardinality == "1:N"


@final
@immutable
class Relation:
    """Хранит концы связи и строит условие соединения по их направлению."""

    parent_schema: SqlIdentifier
    parent_table: SqlIdentifier
    parent_attr: SqlIdentifier
    child_schema: SqlIdentifier
    child_table: SqlIdentifier
    child_attr: SqlIdentifier
    cardinality: Cardinality

    def condition(self, parent_alias: SqlIdentifier, child_alias: SqlIdentifier) -> str:
        return (
            f"{parent_alias.sql()}.{self.parent_attr.sql()} = "
            f"{child_alias.sql()}.{self.child_attr.sql()}"
        )
