"""Запускает профилирование случайных атрибутов таблицы стран."""

import json
from pathlib import Path
from random import Random

from application.metric_response import MetricResponse
from application.query_engine import EngineError
from domain.attribute import Attribute, AttributeMetadata
from domain.cache_layout import CacheLayout
from domain.metrics.frequency import Frequency
from domain.metrics.metric import Metric
from domain.metrics.null_count import NullCount
from domain.metrics.percentiles import Percentiles
from domain.metrics.unique_count import UniqueCount
from domain.partitions.partition import Partition
from domain.partitions.partition_value import PartitionValue, YesterdayPartitionValue
from domain.partitions.partitions import Partitions
from domain.sql_identifier import SqlIdentifier
from domain.table import Table
from domain.tablesample.table_sample_percent import TableSamplePercent
from infrastructure.database.spark.session import PySparkSession
from use_case.profiling import Profiling, SequentialProfiling

_YESTERDAY_PARTITION = YesterdayPartitionValue()


def country_metrics(
    randomizer: Random,
    partition: PartitionValue = _YESTERDAY_PARTITION,
) -> tuple[Metric, ...]:
    payload = json.loads(
        (Path(__file__).parent.parent / "country.json").read_text(encoding="utf-8")
    )
    tables = payload["tables"]
    if len(tables) != 1:
        raise ValueError("country.json must contain exactly one table")
    source = tables[0]
    columns = source["columns"]
    table = Table(
        SqlIdentifier(source["schema"]),
        SqlIdentifier(source["table"]),
        tuple(SqlIdentifier(column["name"]) for column in columns),
        Partitions(
            tuple(
                SqlIdentifier(column["name"])
                for column in columns
                if column["is_partition"]
            ),
            partition,
        ),
    )
    attributes = tuple(
        Attribute(
            table,
            AttributeMetadata(
                SqlIdentifier(column["name"]),
                column["data_type"],
                column["is_pk"],
                False,
            ),
        )
        for column in columns
    )
    metrics: list[Metric] = []
    for attribute in randomizer.sample(attributes, 3):
        metrics.extend((NullCount(attribute), UniqueCount(attribute)))
        for metric in (Percentiles(attribute), Frequency(attribute)):
            if metric.is_allowed():
                metrics.append(metric)
    return tuple(metrics)


def profile(
    metrics: tuple[Metric, ...], profiling: Profiling
) -> tuple[MetricResponse, ...]:
    profiling.check(metrics)
    asts = profiling.asts(metrics)
    tables = tuple(dict.fromkeys(metric.attribute.table for metric in metrics))
    layouts = profiling.layouts(tables)
    mapping = dict(zip(tables, layouts, strict=True))
    attempted: list[CacheLayout] = []
    selections: dict[CacheLayout, Partition | TableSamplePercent] = {}
    responses = []
    try:
        profiling.open()
        for layout in layouts:
            attempted.append(layout)
            selections[layout] = profiling.cache(layout)
        for metric, ast in zip(metrics, asts, strict=True):
            layout = mapping[metric.attribute.table]
            patched = profiling.patch(ast, layout)
            responses.append(profiling.execute(metric, patched, selections[layout]))
    except (EngineError, ValueError) as error:
        profiling.failure(tuple(attempted), tuple(responses), error)
    return profiling.result(tuple(attempted), tuple(responses))


def main() -> None:
    metrics = country_metrics(Random())
    table = metrics[0].attribute.table
    profiling = SequentialProfiling(
        PySparkSession(table.sql()),
        MetricResponse,
    )
    responses = profile(metrics, profiling)
    for metric, response in zip(metrics, responses, strict=True):
        print(
            f"{metric.attribute.sql()} {metric.name()}: "
            f"columns={response.columns()} rows={response.rows()}"
        )


if __name__ == "__main__":
    main()
