"""Таблица и набор переданных атрибутов."""

from typing import final

from domain.partitions.partitions import Partitions
from domain.sql_identifier import SqlIdentifier
from immutable import immutable


@final
@immutable
class Table:
    """Таблица с метаданными выбранных атрибутов и партиций."""

    schema: SqlIdentifier
    name: SqlIdentifier
    attributes: tuple[SqlIdentifier, ...]
    partitions: Partitions

    def sql(self) -> str:
        return f"{self.schema.sql()}.{self.name.sql()}"
