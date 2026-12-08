"""Оборачивает результат PySpark-запроса."""

from typing import Never, final

from py4j.protocol import Py4JError
from pyspark.errors import PySparkException
from pyspark.sql import DataFrame

from immutable import immutable
from use_case.profiling.engine import EngineError


@final
@immutable
class PySparkResult:
    """Предоставляет колонки и строки результата PySpark."""

    _dataframe: DataFrame
    _source: str

    def columns(self) -> tuple[str, ...]:
        try:
            return tuple(self._dataframe.columns)
        except (PySparkException, Py4JError) as error:
            self._failure(error)

    def rows(self) -> tuple[tuple[object, ...], ...]:
        try:
            return tuple(tuple(row) for row in self._dataframe.collect())
        except (PySparkException, Py4JError) as error:
            self._failure(error)

    def _failure(self, error: Exception) -> Never:
        raise EngineError(
            f"Could not read PySpark result for {self._source}"
        ) from error
