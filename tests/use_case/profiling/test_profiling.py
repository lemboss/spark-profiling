from dataclasses import FrozenInstanceError
from typing import final

import pytest
from sqlglot import parse_one

from application.metric_response import MetricResponse
from application.query_engine import EngineError, EngineMemoryError, QueryResultProtocol
from domain.ast import AST, SparkAST
from domain.cache_layout import CacheLayout
from domain.metrics.metric import Metric
from domain.partitions.partition import Partition
from domain.partitions.partition_value import ExplicitPartitionValue
from domain.partitions.partitions import Partitions
from domain.sql_identifier import SqlIdentifier
from domain.table import Table
from domain.tablesample.table_sample_percent import TableSamplePercent
from use_case.profiling import Profiling, ProfilingError, SequentialProfiling


@final
class Session:
    """Записывает операции сессии и поднимает настроенные ошибки."""

    _events: list[str]
    _errors: dict[str, list[EngineError]]

    def __init__(self, events: list[str], errors: dict[str, list[EngineError]]) -> None:
        self._events = events
        self._errors = errors

    def open(self) -> None:
        self._events.append("open")

    def execute(self, ast: AST) -> QueryResultProtocol:
        sql = ast.sql()
        self._events.append(sql)
        for prefix, error in self._errors.items():
            if sql.startswith(prefix) and error:
                raise error.pop(0)
        return QueryResult()

    def close(self) -> None:
        self._events.append("close")
        if self._errors.get("close"):
            raise self._errors["close"].pop(0)


@final
class QueryResult:
    """Предоставляет скалярный результат запроса."""

    def columns(self) -> tuple[str, ...]:
        return ("value",)

    def rows(self) -> tuple[tuple[object, ...], ...]:
        return ((7,),)


@final
class ProbeMetric:
    """Записывает проверки и строит AST метрики."""

    _name: str
    _allowed: bool
    _events: list[str]

    def __init__(self, name: str, allowed: bool, events: list[str]) -> None:
        self._name = name
        self._allowed = allowed
        self._events = events

    def __repr__(self) -> str:
        return self._name

    def is_allowed(self) -> bool:
        self._events.append(f"check:{self._name}")
        return self._allowed

    def name(self) -> str:
        return self._name

    def ast(self) -> AST:
        self._events.append(f"ast:{self._name}")
        return SparkAST(parse_one("SELECT id FROM sales.orders", read="spark"))


@final
class BrokenMetric:
    """Поднимает настроенную ошибку при построении AST."""

    _events: list[str]
    _error: Exception

    def __init__(self, events: list[str], error: Exception) -> None:
        self._events = events
        self._error = error

    def is_allowed(self) -> bool:
        return True

    def name(self) -> str:
        return "broken"

    def ast(self) -> AST:
        self._events.append("ast:broken")
        raise self._error


@final
class FailedValue:
    """Запрещает вычисление значения партиции."""

    def value(self) -> str:
        raise AssertionError("Partition value was evaluated")


def table(name: str, partitions: tuple[str, ...] = ()) -> Table:
    return Table(
        SqlIdentifier("sales"),
        SqlIdentifier(name),
        (SqlIdentifier("id"),),
        Partitions(
            tuple(SqlIdentifier(column) for column in partitions),
            ExplicitPartitionValue("2024-01-02"),
        ),
    )


def profiling(
    events: list[str], errors: dict[str, list[EngineError]]
) -> SequentialProfiling:
    return SequentialProfiling(Session(events, errors), MetricResponse)


def test_profiling_has_no_run_orchestration_method():
    assert not hasattr(SequentialProfiling, "run") and not hasattr(
        Profiling, "run"
    ), "run orchestration remains in profiling use case"


def test_check_checks_metrics_in_order_and_stops_at_first_invalid_metric():
    events: list[str] = []
    target = profiling(events, {})
    metrics = (
        ProbeMetric("first", True, events),
        ProbeMetric("second", False, events),
        ProbeMetric("third", True, events),
    )

    with pytest.raises(ValueError):
        target.check(metrics)

    assert events == [
        "check:first",
        "check:second",
    ], "check did not stop at the first invalid metric"


def test_asts_builds_metric_trees_in_order():
    events: list[str] = []
    target = profiling(events, {})
    metrics = (
        ProbeMetric("first", True, events),
        ProbeMetric("second", True, events),
    )
    asts = target.asts(metrics)

    assert len(asts) == 2 and events == [
        "ast:first",
        "ast:second",
    ], "AST phase changed metric order"


def test_ast_failure_occurs_without_opening_session():
    events: list[str] = []
    error = RuntimeError("ast failed")
    metric = BrokenMetric(events, error)

    with pytest.raises(RuntimeError) as raised:
        profiling(events, {}).asts((metric,))

    assert (
        raised.value is error and "open" not in events
    ), "AST failure was replaced or opened the session"


def test_open_delegates_to_session():
    events: list[str] = []
    profiling(events, {}).open()

    assert events == ["open"], "open did not delegate to Spark session"


def test_execute_creates_response_from_query_result():
    events: list[str] = []
    target = profiling(events, {})
    metric = ProbeMetric("metric", True, events)
    selection = TableSamplePercent()
    response = target.execute(metric, metric.ast(), selection)

    assert (
        response.value() == 7
        and response.selection() is selection
        and events[-1] == "SELECT\n  id\nFROM sales.orders"
    ), "execute did not create response from query result"


def test_execute_uses_passed_response_class():
    events: list[str] = []

    @final
    class CapturedResponse:
        """Записывает аргументы конструктора ответа."""

        def __init__(
            self,
            metric: Metric,
            columns: tuple[str, ...],
            rows: tuple[tuple[object, ...], ...],
            selection: Partition | TableSamplePercent,
        ) -> None:
            events.append(f"response:{metric!r}:{columns}:{rows}:{selection!r}")

    metric = ProbeMetric("metric", True, events)
    target = SequentialProfiling(Session(events, {}), CapturedResponse)
    selection = Partition(SqlIdentifier("business_day"), "2024-01-02")
    response = target.execute(metric, metric.ast(), selection)

    assert (
        type(response) is CapturedResponse
        and events[-1]
        == "response:metric:('value',):((7,),):Partition(_column=SqlIdentifier(text='business_day'), _value='2024-01-02')"
    ), "execute ignored the passed response class"


def test_sequential_profiling_is_immutable():
    target = profiling([], {})

    with pytest.raises(FrozenInstanceError):
        target._session = Session([], {})

    assert target._session is not None, "profiling session changed after assignment"


def test_layouts_deduplicate_tables_and_create_unique_names():
    layouts = profiling([], {}).layouts(
        (table("orders"), table("orders"), table("items"))
    )

    assert (
        len(layouts) == 2
        and len({layout.name().sql() for layout in layouts}) == 2
        and all(len(layout.name().sql().rsplit("_", 1)[1]) == 16 for layout in layouts)
    ), "layouts did not deduplicate tables or create unique names"


def test_cache_executes_layout_ast():
    events: list[str] = []
    target = profiling(events, {})
    layout = target.layouts((table("orders"),))[0]
    selection = target.cache(layout)

    assert (
        len(events) == 1
        and "TABLESAMPLE (1 PERCENT)" in events[0]
        and selection.value() == 1.0
    ), "cache did not sample and return its selection"


def test_cache_does_not_evaluate_partition_value_without_columns():
    events: list[str] = []
    source = Table(
        SqlIdentifier("sales"),
        SqlIdentifier("orders"),
        (SqlIdentifier("id"),),
        Partitions((), FailedValue()),
    )

    selection = profiling(events, {}).cache(CacheLayout(source, SqlIdentifier("cache")))

    assert (
        selection.value() == 1.0 and "TABLESAMPLE (1 PERCENT)" in events[0]
    ), "cache evaluated an unused partition value"


def test_cache_halves_sample_after_memory_errors_and_cleans_failed_layouts():
    events: list[str] = []
    error = EngineMemoryError("out of memory")
    target = profiling(events, {"CACHE": [error]})
    layout = target.layouts((table("orders"),))[0]
    selection = target.cache(layout)

    assert (
        selection.value() == 0.5
        and "TABLESAMPLE (1 PERCENT)" in events[0]
        and "TABLESAMPLE (0.5 PERCENT)" in events[2]
        and sum(event.startswith("CACHE") for event in events) == 2
        and sum(event.startswith("UNCACHE") for event in events) == 1
    ), "cache did not retry with a halved sample and clean failed attempts"


def test_cache_stops_after_ten_sample_attempts_and_cleans_last_layout():
    events: list[str] = []
    error = EngineMemoryError("out of memory")
    target = profiling(events, {"CACHE": [error] * 10})
    layout = target.layouts((table("orders"),))[0]

    with pytest.raises(EngineMemoryError) as raised:
        target.cache(layout)

    assert (
        raised.value is error
        and sum(event.startswith("CACHE") for event in events) == 10
        and sum(event.startswith("UNCACHE") for event in events) == 10
        and tuple(
            event.split("TABLESAMPLE (")[1].split(" PERCENT")[0]
            for event in events
            if "TABLESAMPLE" in event
        )
        == tuple(format(1 / 2**attempt, "g") for attempt in range(10))
    ), "cache exceeded ten attempts or failed to clean the last one"


def test_cache_does_not_retry_non_memory_failures():
    events: list[str] = []
    error = EngineError("cache failed")
    target = profiling(events, {"CACHE": [error]})
    layout = target.layouts((table("orders"),))[0]

    with pytest.raises(EngineError) as raised:
        target.cache(layout)

    assert (
        raised.value is error
        and sum(event.startswith("CACHE") for event in events) == 1
        and not any(event.startswith("UNCACHE") for event in events)
    ), "cache retried or cleaned up after an ordinary Spark failure"


def test_cache_stops_retry_when_failed_layout_cannot_be_removed():
    events: list[str] = []
    error = EngineMemoryError("out of memory")
    drop_error = EngineError("drop failed")
    target = profiling(events, {"CACHE": [error], "UNCACHE": [drop_error]})
    layout = target.layouts((table("orders"),))[0]

    with pytest.raises(EngineError) as raised:
        target.cache(layout)

    assert (
        raised.value is drop_error
        and sum(event.startswith("CACHE") for event in events) == 1
        and sum(event.startswith("UNCACHE") for event in events) == 1
    ), "cache retried after cleanup failed"


def test_patch_replaces_metric_table_with_layout_cache():
    events: list[str] = []
    target = profiling(events, {})
    layout = target.layouts((table("orders"),))[0]
    metric = ProbeMetric("metric", True, events)

    assert (
        target.patch(metric.ast(), layout).sql().endswith(f"FROM {layout.name().sql()}")
    ), "patch did not point metric query at cache"


def test_result_uncaches_in_reverse_order_before_closing():
    events: list[str] = []
    target = profiling(events, {})
    layouts = target.layouts((table("orders"), table("items")))
    target.result(layouts, ())

    assert events == [layout.drop().sql() for layout in reversed(layouts)] + [
        "close"
    ], "result cleanup order changed"


def test_result_closes_after_uncache_failure_and_reports_it():
    events: list[str] = []
    error = EngineError("uncache failed")
    target = profiling(events, {"UNCACHE": [error, error]})
    layouts = target.layouts((table("orders"), table("items")))

    with pytest.raises(ProfilingError) as raised:
        target.result(layouts, ())

    assert (
        raised.value.cause() is error
        and events == [layout.drop().sql() for layout in reversed(layouts)] + ["close"]
        and len(raised.value.__notes__) == 1
    ), "result skipped cleanup or lost uncache failures"


def test_failure_preserves_error_and_responses_and_cleans_all_layouts():
    events: list[str] = []
    error = EngineError("execute failed")
    close_error = EngineError("close failed")
    target = profiling(events, {"close": [close_error]})
    layouts = target.layouts((table("orders"), table("items")))
    response = MetricResponse(
        ProbeMetric("metric", True, events), ("value",), (), TableSamplePercent()
    )

    with pytest.raises(ProfilingError) as raised:
        target.failure(layouts, (response,), error)

    assert (
        raised.value.cause() is error
        and raised.value.__cause__ is error
        and raised.value.responses() == (response,)
        and events == [layout.drop().sql() for layout in reversed(layouts)] + ["close"]
        and len(error.__notes__) == 1
    ), "failure lost cause, responses, or cleanup errors"


def test_empty_layouts_still_close_session():
    events: list[str] = []
    profiling(events, {}).result((), ())

    assert events == ["close"], "empty layout cleanup did not close session"


def test_cache_filters_partition_and_returns_selection():
    events: list[str] = []
    target = profiling(events, {})
    layout = target.layouts((table("orders", ("business_day",)),))[0]

    selection = target.cache(layout)

    assert (
        selection == Partition(SqlIdentifier("business_day"), "2024-01-02")
        and "WHERE\n  business_day = '2024-01-02'" in events[0]
    ), "cache did not filter and return its selected partition"


def test_partition_cache_does_not_retry_memory_errors_with_table_sample():
    events: list[str] = []
    error = EngineMemoryError("out of memory")
    target = profiling(events, {"CACHE": [error]})
    layout = target.layouts((table("orders", ("business_day",)),))[0]

    with pytest.raises(EngineMemoryError) as raised:
        target.cache(layout)

    assert (
        raised.value is error and len(events) == 1 and "TABLESAMPLE" not in events[0]
    ), "partition cache retried with a sample"
