"""Колонки партиций и стратегия вычисления их значения."""

from typing import final

from domain.partitions.partition import Partition
from domain.partitions.partition_value import PartitionValue
from domain.sql_identifier import SqlIdentifier
from immutable import immutable


@final
@immutable
class Partitions:
    """Выбирает приоритетную колонку партиции."""

    _columns: tuple[SqlIdentifier, ...]
    _value: PartitionValue

    def __post_init__(self) -> None:
        if self._value is None:
            raise ValueError("Partition value cannot be null")
        object.__setattr__(self, "_columns", tuple(self._columns))

    def columns(self) -> tuple[SqlIdentifier, ...]:
        return self._columns

    def partitioned(self) -> bool:
        return bool(self._columns)

    def selection(self) -> Partition:
        if not self._columns:
            raise ValueError("Partition columns cannot be empty")
        column = next(
            (
                column
                for keyword in ("day", "month", "year")
                for column in self._columns
                if keyword in column.sql().casefold()
            ),
            self._columns[0],
        )
        return Partition(column, self._value.value())
