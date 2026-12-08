"""Выполняет SQL метрик в локальной Spark-сессии поверх Parquet."""

from typing import final

from py4j.java_gateway import JavaObject
from py4j.protocol import Py4JError, Py4JJavaError
from pyspark.errors import PySparkException
from pyspark.errors import UnknownException as PySparkUnknownException
from pyspark.errors.exceptions.captured import (
    CapturedException,
)
from pyspark.errors.exceptions.captured import (
    UnknownException as CapturedUnknownException,
)
from pyspark.sql import SparkSession

from domain.ast import AST
from domain.sql_identifier import SqlIdentifier
from infrastructure.database.spark.result import PySparkResult
from use_case.profiling.engine import EngineError, EngineMemoryError
from use_case.profiling.query_result import QueryResultProtocol


@final
class PySparkSession:
    """Открывает локальную Spark-сессию и предоставляет Parquet как global temp view."""

    _JAVA_MEMORY = "java.lang.OutOfMemoryError"
    _source: str
    _view: SqlIdentifier
    _sessions: list[SparkSession]

    def __init__(self, source: str, view: SqlIdentifier) -> None:
        self._source = source
        self._view = view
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
            session.read.parquet(self._source).createOrReplaceGlobalTempView(
                self._view.sql()
            )
        except (PySparkException, Py4JError) as error:
            raise EngineError(
                f"Could not open Spark session for {self._source}"
            ) from error

    def execute(self, ast: AST) -> QueryResultProtocol:
        if not self._sessions:
            raise EngineError(f"Spark session is not open for {self._source}")
        try:
            return PySparkResult(self._sessions[0].sql(ast.sql()), self._source)
        except MemoryError as error:
            raise EngineMemoryError(
                f"Could not execute metric in Spark session for {self._source}"
            ) from error
        except Py4JJavaError as error:
            if self._java(error.java_exception):
                raise EngineMemoryError(
                    f"Could not execute metric in Spark session for {self._source}"
                ) from error
            raise EngineError(
                f"Could not execute metric in Spark session for {self._source}"
            ) from error
        except CapturedUnknownException as error:
            if self._unknown(error):
                raise EngineMemoryError(
                    f"Could not execute metric in Spark session for {self._source}"
                ) from error
            raise EngineError(
                f"Could not execute metric in Spark session for {self._source}"
            ) from error
        except PySparkUnknownException as error:
            if error.message.partition(":")[0] == self._JAVA_MEMORY:
                raise EngineMemoryError(
                    f"Could not execute metric in Spark session for {self._source}"
                ) from error
            raise EngineError(
                f"Could not execute metric in Spark session for {self._source}"
            ) from error
        except (PySparkException, Py4JError) as error:
            raise EngineError(
                f"Could not execute metric in Spark session for {self._source}"
            ) from error

    def _java(self, error: JavaObject) -> bool:
        current = error
        while current is not None:
            if current.getClass().getName() == self._JAVA_MEMORY:
                return True
            current = current.getCause()
        return False

    def _unknown(self, error: CapturedException) -> bool:
        current = error
        while current is not None:
            if current.desc.partition(":")[0] == self._JAVA_MEMORY:
                return True
            current = current.cause
        return False

    def close(self) -> None:
        if not self._sessions:
            return
        session = self._sessions.pop()
        try:
            session.stop()
        except (PySparkException, Py4JError) as error:
            self._sessions.append(session)
            raise EngineError(
                f"Could not close Spark session for {self._source}"
            ) from error
