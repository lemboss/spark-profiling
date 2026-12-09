from random import Random
from typing import Never, final

import pytest

from application.metric_response import MetricResponse
from application.query_engine import EngineError
from domain.ast import AST
from domain.attribute import Attribute, AttributeMetadata
from domain.cache_layout import CacheLayout
from domain.metrics.metric import Metric
from domain.metrics.null_count import NullCount
from domain.partitions.partition import Partition
from domain.partitions.partition_value import ExplicitPartitionValue
from domain.partitions.partitions import Partitions
from domain.sql_identifier import SqlIdentifier
from domain.table import Table
from domain.tablesample.table_sample_percent import TableSamplePercent
from profile_country import country_metrics, profile
from use_case.profiling import ProfilingError


@final
class RecordingProfiling:
    """Записывает порядок вызовов профилирования."""

    metrics: tuple[Metric, ...]
    cache_failure: bool
    events: list[str]
    _layouts: tuple[CacheLayout, ...]
    selections: dict[str, Partition | TableSamplePercent]
    executed_selections: list[Partition | TableSamplePercent]

    def __init__(self, metrics: tuple[Metric, ...], cache_failure: bool) -> None:
        self.metrics = metrics
        self.cache_failure = cache_failure
        self.events = []
        self.selections = {}
        self.executed_selections = []
        tables = tuple(dict.fromkeys(metric.attribute.table for metric in metrics))
        self._layouts = tuple(
            CacheLayout(table, SqlIdentifier(f"country_cache_{index}"))
            for index, table in enumerate(tables)
        )

    def check(self, metrics: tuple[Metric, ...]) -> None:
        self.events.append("check")

    def asts(self, metrics: tuple[Metric, ...]) -> tuple[AST, ...]:
        self.events.append("asts")
        return tuple(metric.ast() for metric in self.metrics)

    def layouts(self, tables: tuple[Table, ...]) -> tuple[CacheLayout, ...]:
        self.events.append("layouts")
        return self._layouts

    def open(self) -> None:
        self.events.append("open")

    def cache(self, layout: CacheLayout) -> Partition | TableSamplePercent:
        self.events.append(f"cache:{layout.name().sql()}")
        if self.cache_failure:
            raise EngineError("cache failed")
        selection = TableSamplePercent()
        self.selections[layout.name().sql()] = selection
        return selection

    def patch(self, ast: AST, layout: CacheLayout) -> AST:
        self.events.append(f"patch:{layout.name().sql()}")
        return ast

    def execute(
        self,
        metric: Metric,
        ast: AST,
        selection: Partition | TableSamplePercent,
    ) -> MetricResponse:
        self.events.append(f"execute:{metric.attribute.table.name.sql()}")
        self.executed_selections.append(selection)
        return MetricResponse(metric, ("count",), ((2,),), selection)

    def result(
        self,
        layouts: tuple[CacheLayout, ...],
        responses: tuple[MetricResponse, ...],
    ) -> tuple[MetricResponse, ...]:
        self.events.append("result")
        return responses

    def failure(
        self,
        layouts: tuple[CacheLayout, ...],
        responses: tuple[MetricResponse, ...],
        error: Exception,
    ) -> Never:
        names = tuple(layout.name().sql() for layout in layouts)
        self.events.append(f"failure:{names}:{len(responses)}")
        raise ProfilingError(error, responses) from error


def country_metric(table_name: str) -> NullCount:
    table = Table(
        SqlIdentifier("default"),
        SqlIdentifier(table_name),
        (SqlIdentifier("code"),),
        Partitions((), ExplicitPartitionValue("unused")),
    )
    return NullCount(
        Attribute(
            table,
            AttributeMetadata(SqlIdentifier("code"), "STRING", False, False),
        )
    )


def test_profile_runs_phases_in_order() -> None:
    metrics = (country_metric("country_one"), country_metric("country_two"))
    profiling = RecordingProfiling(metrics, False)
    profile(metrics, profiling)

    assert profiling.events == [
        "check",
        "asts",
        "layouts",
        "open",
        "cache:country_cache_0",
        "cache:country_cache_1",
        "patch:country_cache_0",
        "execute:country_one",
        "patch:country_cache_1",
        "execute:country_two",
        "result",
    ], "profiling phases ran out of order"


def test_profile_failure_cleans_attempted_layout_after_cache_error() -> None:
    metric = country_metric("country_one")
    profiling = RecordingProfiling((metric,), True)
    with pytest.raises(ProfilingError) as failure:
        profile((metric,), profiling)

    assert (
        tuple(profiling.events),
        isinstance(failure.value.cause(), EngineError),
        failure.value.cause().args,
        failure.value.responses(),
    ) == (
        (
            "check",
            "asts",
            "layouts",
            "open",
            "cache:country_cache_0",
            "failure:('country_cache_0',):0",
        ),
        True,
        ("cache failed",),
        (),
    ), "cache failure did not pass attempted cleanup state to failure"


def test_profile_reuses_each_table_selection_for_its_metrics() -> None:
    metrics = (
        country_metric("country_one"),
        country_metric("country_one"),
        country_metric("country_two"),
    )
    profiling = RecordingProfiling(metrics, False)
    responses = profile(metrics, profiling)

    assert (
        responses[0].selection() is responses[1].selection()
        and responses[0].selection() is profiling.executed_selections[0]
        and responses[1].selection() is profiling.executed_selections[1]
        and responses[2].selection() is profiling.executed_selections[2]
        and responses[0].selection() is not responses[2].selection()
    ), "profile did not share selections only within each table"


def test_country_metrics_add_allowed_metrics_after_base_pair() -> None:
    metrics = country_metrics(Random(15))

    assert tuple((metric.attribute.sql(), metric.name()) for metric in metrics) == (
        ("friendshipMark", "null_count"),
        ("friendshipMark", "unique_count"),
        ("friendshipMark", "frequency"),
        ("code", "null_count"),
        ("code", "unique_count"),
        ("code", "percentiles"),
        ("code", "frequency"),
        ("globalKey", "null_count"),
        ("globalKey", "unique_count"),
        ("globalKey", "frequency"),
    ), "country metrics did not preserve the expected per-attribute order"


def test_country_metrics_include_technical_columns_as_disallowed() -> None:
    metrics = country_metrics(Random(6))
    technical = tuple(
        metric.attribute.sql() for metric in metrics if not metric.is_allowed()
    )

    assert technical == (
        "CTL_ACTION",
        "CTL_ACTION",
    ), "technical columns were filtered or allowed"


def test_country_metrics_build_table_from_country_metadata() -> None:
    table = country_metrics(Random(6))[0].attribute.table

    assert (
        table.sql(),
        tuple(attribute.sql() for attribute in table.attributes),
        tuple(partition.sql() for partition in table.partitions.columns()),
    ) == (
        "default.com_sbt_bm_ucp_common_model_dictionary_Country",
        (
            "code",
            "countryCode",
            "CTL_ACTION",
            "CTL_CSN",
            "CTL_LOADING",
            "CTL_VALIDFROM",
            "friendshipMark",
            "friendshipMark_short_foreign_key",
            "globalKey",
            "id",
            "iso2Code",
            "key",
            "name",
            "nameInEnglish",
            "objectId",
            "oksm",
        ),
        (),
    ), "table metadata did not match country.json"
