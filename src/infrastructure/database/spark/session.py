"""Выполняет SQL метрик в локальной Spark-сессии."""

from typing import final

from py4j.protocol import Py4JError, Py4JJavaError
from pyspark.errors import PySparkException
from pyspark.errors import UnknownException as PySparkUnknownException
from pyspark.errors.exceptions.captured import (
    UnknownException as CapturedUnknownException,
)
from pyspark.sql import SparkSession

from domain.ast import AST
from infrastructure.database.spark.errors import PySparkErrors
from infrastructure.database.spark.result import PySparkResult
from use_case.profiling.engine import EngineError
from use_case.profiling.query_result import QueryResultProtocol


@final
class PySparkSession:
    """Открывает локальную Spark-сессию и выполняет SQL над таблицами."""

    _source: str
    _sessions: list[SparkSession]

    def __init__(self, source: str) -> None:
        self._source = source
        self._sessions = []

    def open(self) -> None:
        if self._sessions:
            raise EngineError(f"Spark session is already open for {self._source}")
        try:
            session = (
                SparkSession.builder.master("local[1]")
                .appName("profiling")
                .config("spark.hadoop.dfs.client.use.datanode.hostname", "true")
                .getOrCreate()
            )
            self._sessions.append(session)
        except (PySparkException, Py4JError) as error:
            PySparkErrors(self._source).open(error)

    def execute(self, ast: AST) -> QueryResultProtocol:
        if not self._sessions:
            raise EngineError(f"Spark session is not open for {self._source}")
        try:
            return PySparkResult(self._sessions[0].sql(ast.sql()), self._source)
        except MemoryError as error:
            PySparkErrors(self._source).memory(error)
        except Py4JJavaError as error:
            PySparkErrors(self._source).java(error)
        except CapturedUnknownException as error:
            PySparkErrors(self._source).captured(error)
        except PySparkUnknownException as error:
            PySparkErrors(self._source).unknown(error)
        except (PySparkException, Py4JError) as error:
            PySparkErrors(self._source).execute(error)

    def close(self) -> None:
        if not self._sessions:
            return
        session = self._sessions.pop()
        try:
            session.stop()
        except (PySparkException, Py4JError) as error:
            self._sessions.append(session)
            PySparkErrors(self._source).close(error)
