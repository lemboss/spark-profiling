"""Направленная связь между атрибутами таблиц."""

from typing import final

from domain.relations.cardinality import Cardinality
from domain.sql_identifier import SqlIdentifier
from immutable import immutable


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
