"""Профили, формирующие AST Spark SQL."""

from __future__ import annotations

from abc import ABC, abstractmethod

from .ast import SparkAst
from .metadata import ColumnKind, INTEGER_TYPES, ProfilingMeta


class Profile(ABC):
    """Контракт профилей и AST-модификаторов."""

    @abstractmethod
    def ast(self, tree: SparkAst | None = None) -> SparkAst:
        """Возвращает AST профиля с методом sql() без параметров."""


class BaseStatistics(Profile):
    """Создаёт AST base_statistics без ограничений чтения."""

    def __init__(self, meta: ProfilingMeta) -> None:
        self._meta = meta

    def ast(self, tree: SparkAst | None = None) -> SparkAst:
        if tree is not None:
            raise ValueError("BaseStatistics создаёт новое AST и не принимает существующее дерево")

        from sqlglot import exp, parse_one

        query = parse_one(self._sql(), read="spark")
        sources = list(query.find_all(exp.Table))
        if len(sources) != 1:
            raise ValueError("BaseStatistics должен читать ровно одну физическую таблицу")

        # Модификаторы применяются к конкретному источнику, не к имени таблицы.
        sources[0].meta["profiling_source"] = True
        return SparkAst(query)

    def _sql(self) -> str:
        metrics = ["COUNT(*) AS TOTAL_ROWS"]

        for column in self._meta.columns:
            if column.kind is ColumnKind.SYSTEM:
                continue

            name = column.name
            alias = column.alias
            metrics.extend(
                [
                    f"SUM(CASE WHEN {name} IS NULL THEN 1 ELSE 0 END) AS {alias}_NULL_COUNT",
                    f"COUNT(DISTINCT {name}) AS {alias}_UNIQUE_COUNT",
                ]
            )

            if column.kind is ColumnKind.IDENTIFIER:
                continue
            if column.kind is ColumnKind.NUMERIC:
                value = f"CAST({name} AS DOUBLE)" if column.data_type in INTEGER_TYPES else name
                metrics.extend(
                    [
                        f"SUM({value}) AS {alias}_SUM",
                        f"MIN({value}) AS {alias}_MIN",
                        f"MAX({value}) AS {alias}_MAX",
                        f"ROUND(AVG({value}), 4) AS {alias}_AVG",
                        f"ROUND(STDDEV({value}), 4) AS {alias}_STDDEV",
                    ]
                )
            elif column.kind is ColumnKind.DATE_TIME:
                metrics.extend([f"MIN({name}) AS {alias}_MIN", f"MAX({name}) AS {alias}_MAX"])
            elif column.kind is ColumnKind.STRING_DATE:
                value = f"CAST({name} AS TIMESTAMP)"
                metrics.extend([f"MIN({value}) AS {alias}_MIN", f"MAX({value}) AS {alias}_MAX"])

        return "SELECT\n    " + ",\n    ".join(metrics) + f"\nFROM {self._meta.table.sql_name}"
