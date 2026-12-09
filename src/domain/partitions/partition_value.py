"""Значение, выбираемое для партиции таблицы."""

from datetime import date, timedelta
from typing import Protocol, final

from immutable import immutable


class PartitionValue(Protocol):
    """Описывает источник строкового значения партиции."""

    def value(self) -> str: ...


@final
@immutable
class YesterdayPartitionValue:
    """Вычисляет дату вчерашнего дня для партиции."""

    def value(self) -> str:
        return (date.today() - timedelta(days=1)).isoformat()


@final
@immutable
class ExplicitPartitionValue:
    """Хранит явно заданное значение партиции."""

    _value: str

    def __post_init__(self) -> None:
        if not self._value.strip():
            raise ValueError("Partition value cannot be empty")

    def value(self) -> str:
        return self._value
