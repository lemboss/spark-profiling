"""Последовательное выполнение набора метрик профилирования."""

from typing import Never, Protocol, final
from uuid import uuid4

from domain.ast import AST
from domain.metrics.metric import Metric
from domain.partitions.partition import Partition
from domain.partitions.partition_patch import PartitionPatch
from domain.sql_identifier import SqlIdentifier
from domain.table import Table
from domain.table_patch import TablePatch
from domain.tablesample.table_sample_patch import TableSamplePatch
from domain.tablesample.table_sample_percent import TableSamplePercent
from immutable import immutable
from use_case.profiling.cache_layout import CacheLayout
from use_case.profiling.engine import EngineError, EngineMemoryError, EngineProtocol
from use_case.profiling.metric_response import MetricResponse
from use_case.profiling.query_result import QueryResultProtocol


class Profiling(Protocol):
    """Описывает отдельные фазы запуска профилирования."""

    def check(self, metrics: tuple[Metric, ...]) -> None: ...

    def asts(self, metrics: tuple[Metric, ...]) -> tuple[AST, ...]: ...

    def open(self) -> None: ...

    def execute(
        self,
        metric: Metric,
        ast: AST,
        selection: Partition | TableSamplePercent,
    ) -> MetricResponse: ...

    def layouts(self, tables: tuple[Table, ...]) -> tuple[CacheLayout, ...]: ...

    def cache(self, layout: CacheLayout) -> Partition | TableSamplePercent: ...

    def patch(self, ast: AST, layout: CacheLayout) -> AST: ...

    def result(
        self, layouts: tuple[CacheLayout, ...], responses: tuple[MetricResponse, ...]
    ) -> tuple[MetricResponse, ...]: ...

    def failure(
        self,
        layouts: tuple[CacheLayout, ...],
        responses: tuple[MetricResponse, ...],
        error: Exception,
    ) -> Never: ...


@final
class ProfilingError(Exception):
    """Сохраняет исходную ошибку и выполненные ответы метрик."""

    _cause: Exception
    _responses: tuple[MetricResponse, ...]

    def __init__(self, cause: Exception, responses: tuple[MetricResponse, ...]) -> None:
        super().__init__(str(cause))
        self._cause = cause
        self._responses = tuple(responses)

    def cause(self) -> Exception:
        return self._cause

    def responses(self) -> tuple[MetricResponse, ...]:
        return self._responses


@final
@immutable
class SequentialProfiling:
    """Проверяет метрики, строит запросы и выполняет их по очереди."""

    _session: EngineProtocol
    _response: type[MetricResponse]

    def __init__(self, session: EngineProtocol, response: type[MetricResponse]) -> None:
        object.__setattr__(self, "_session", session)
        object.__setattr__(self, "_response", response)

    def check(self, metrics: tuple[Metric, ...]) -> None:
        for metric in metrics:
            if not metric.is_allowed():
                raise ValueError(f"Неразрешенная метрика: {metric!r}")

    def asts(self, metrics: tuple[Metric, ...]) -> tuple[AST, ...]:
        return tuple(metric.ast() for metric in metrics)

    def open(self) -> None:
        self._session.open()

    def execute(
        self,
        metric: Metric,
        ast: AST,
        selection: Partition | TableSamplePercent,
    ) -> MetricResponse:
        result: QueryResultProtocol = self._session.execute(ast)
        return self._response(metric, result.columns(), result.rows(), selection)

    def layouts(self, tables: tuple[Table, ...]) -> tuple[CacheLayout, ...]:
        return tuple(
            CacheLayout(
                table, SqlIdentifier(f"cache_{table.name.sql()}_{uuid4().hex[:16]}")
            )
            for table in dict.fromkeys(tables)
        )

    def cache(self, layout: CacheLayout) -> Partition | TableSamplePercent:
        if layout.partitioned():
            selection = layout.partition()
            self._session.execute(PartitionPatch(layout.ast(), selection).ast())
            return selection
        percent = TableSamplePercent()
        for attempt in range(10):
            try:
                self._session.execute(TableSamplePatch(layout.ast(), percent).ast())
                return percent
            except EngineMemoryError:
                self._session.execute(layout.drop())
                if attempt == 9:
                    raise
                percent = percent.decrease()
        raise AssertionError("Unreachable sample retry state")

    def patch(self, ast: AST, layout: CacheLayout) -> AST:
        return TablePatch(ast, layout.name()).ast()

    def _cleanup(self, layouts: tuple[CacheLayout, ...]) -> tuple[EngineError, ...]:
        errors: list[EngineError] = []
        for layout in reversed(layouts):
            try:
                self._session.execute(layout.drop())
            except EngineError as error:
                errors.append(error)
        try:
            self._session.close()
        except EngineError as error:
            errors.append(error)
        return tuple(errors)

    def result(
        self, layouts: tuple[CacheLayout, ...], responses: tuple[MetricResponse, ...]
    ) -> tuple[MetricResponse, ...]:
        errors = self._cleanup(layouts)
        if errors:
            failure = ProfilingError(errors[0], responses)
            for error in errors[1:]:
                failure.add_note(f"Ошибка очистки: {error}")
            raise failure from errors[0]
        return tuple(responses)

    def failure(
        self,
        layouts: tuple[CacheLayout, ...],
        responses: tuple[MetricResponse, ...],
        error: Exception,
    ) -> Never:
        for cleanup_error in self._cleanup(layouts):
            error.add_note(f"Ошибка очистки: {cleanup_error}")
        raise ProfilingError(error, responses) from error
