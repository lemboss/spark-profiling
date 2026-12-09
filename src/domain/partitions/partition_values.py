"""Выбирает актуальное значение из спецификаций партиций Spark."""

from datetime import date
from typing import final

from domain.partitions.partition import Partition
from domain.sql_identifier import SqlIdentifier
from immutable import immutable


@final
@immutable
class PartitionValues:
    """Хранит спецификации партиций и выбирает последнюю из группы part_1."""

    _values: tuple[str, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "_values", tuple(self._values))

    def latest(self) -> Partition:
        if not self._values:
            raise ValueError("Partition values cannot be empty")
        specs = tuple(self._partitions(value) for value in self._values)
        column = self._column(specs[0])
        values = tuple(self._value(spec, column) for spec in specs)
        return Partition(
            column, max(values, key=lambda value: self._order(column, value))
        )

    def _partitions(self, value: str) -> tuple[Partition, ...]:
        partitions = []
        for component in value.split("/"):
            column, separator, content = component.partition("=")
            if not separator or not column or not content:
                raise ValueError(f"Invalid Spark partition specification: {value!r}")
            partitions.append(Partition(SqlIdentifier(column), content))
        return tuple(partitions)

    def _column(self, partitions: tuple[Partition, ...]) -> SqlIdentifier:
        matches = tuple(
            partition
            for partition in partitions
            if partition.column().sql().casefold().startswith("part_1")
        )
        if not matches:
            raise ValueError("Partition values do not contain a part_1 column")
        return next(
            (
                partition.column()
                for keyword in ("day", "month", "year")
                for partition in matches
                if keyword in partition.column().sql().casefold()
            ),
            matches[0].column(),
        )

    def _value(self, partitions: tuple[Partition, ...], column: SqlIdentifier) -> str:
        for partition in partitions:
            if partition.column() == column:
                return partition.value()
        raise ValueError(f"Partition specification does not contain {column.sql()}")

    def _order(self, column: SqlIdentifier, value: str) -> tuple[int, int, int]:
        try:
            name = column.sql().casefold()
            if "day" in name:
                parsed = date.fromisoformat(value)
                return parsed.year, parsed.month, parsed.day
            if "month" in name:
                year, month = (int(part) for part in value.split("-"))
                parsed = date(year, month, 1)
                return parsed.year, parsed.month, parsed.day
            return int(value), 1, 1
        except ValueError as error:
            raise ValueError(
                f"Invalid value {value!r} for partition {column.sql()}"
            ) from error
