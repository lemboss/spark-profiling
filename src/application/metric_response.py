"""Результат выполнения одной метрики."""

from typing import final

from application.query_engine import QueryResultProtocol
from domain.metrics.metric import Metric
from domain.partitions.partition import Partition
from domain.tablesample.table_sample_percent import TableSamplePercent
from immutable import immutable


@final
@immutable
class MetricResponse(QueryResultProtocol):
    """Хранит колонки и строки результата метрики."""

    _metric: Metric
    _columns: tuple[str, ...]
    _rows: tuple[tuple[object, ...], ...]
    _selection: Partition | TableSamplePercent

    def __post_init__(self) -> None:
        object.__setattr__(self, "_columns", tuple(self._columns))
        object.__setattr__(self, "_rows", tuple(tuple(row) for row in self._rows))
        if not self._columns:
            raise ValueError("Metric response columns cannot be empty")
        if any(len(row) != len(self._columns) for row in self._rows):
            raise ValueError("Metric response row width does not match columns")

    def value(self) -> object:
        if len(self._columns) != 1 or len(self._rows) != 1:
            raise ValueError("Metric response is not scalar")
        return self._rows[0][0]

    def columns(self) -> tuple[str, ...]:
        return self._columns

    def rows(self) -> tuple[tuple[object, ...], ...]:
        return self._rows

    def selection(self) -> Partition | TableSamplePercent:
        return self._selection
