"""Хранит долю выборки для TABLESAMPLE."""

from typing import final

from immutable import immutable


@final
@immutable
class TableSamplePercent:
    """Описывает неизменяемый процент выборки."""

    _percent: float = 1.0

    def value(self) -> float:
        return self._percent

    def decrease(self) -> "TableSamplePercent":
        return TableSamplePercent(self._percent / 2)
