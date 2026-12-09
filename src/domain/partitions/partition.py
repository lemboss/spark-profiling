"""Выбранная колонка и её значение партиции."""

from typing import final

from domain.sql_identifier import SqlIdentifier
from immutable import immutable


@final
@immutable
class Partition:
    """Связывает колонку с уже вычисленным значением партиции."""

    _column: SqlIdentifier
    _value: str

    def column(self) -> SqlIdentifier:
        return self._column

    def value(self) -> str:
        return self._value
