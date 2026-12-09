"""Преобразует ошибки PySpark в ошибки движка профилирования."""

from typing import ClassVar, Never, final

from py4j.java_gateway import JavaObject
from py4j.protocol import Py4JJavaError
from pyspark.errors import UnknownException as PySparkUnknownException
from pyspark.errors.exceptions.captured import (
    CapturedException,
)
from pyspark.errors.exceptions.captured import (
    UnknownException as CapturedUnknownException,
)

from immutable import immutable
from use_case.profiling.engine import EngineError, EngineMemoryError


@final
@immutable
class PySparkErrors:
    """Преобразует ошибки жизненного цикла Spark-сессии в ошибки движка."""

    _JAVA_MEMORY: ClassVar[str] = "java.lang.OutOfMemoryError"
    _source: str

    def open(self, error: Exception) -> Never:
        raise EngineError(f"Could not open Spark session for {self._source}") from error

    def memory(self, error: Exception) -> Never:
        raise EngineMemoryError(
            f"Could not execute metric in Spark session for {self._source}"
        ) from error

    def java(self, error: Py4JJavaError) -> Never:
        if self._java(error.java_exception):
            self.memory(error)
        self.execute(error)

    def captured(self, error: CapturedUnknownException) -> Never:
        if self._captured(error):
            self.memory(error)
        self.execute(error)

    def unknown(self, error: PySparkUnknownException) -> Never:
        if error.message.partition(":")[0] == self._JAVA_MEMORY:
            self.memory(error)
        self.execute(error)

    def execute(self, error: Exception) -> Never:
        raise EngineError(
            f"Could not execute metric in Spark session for {self._source}"
        ) from error

    def close(self, error: Exception) -> Never:
        raise EngineError(
            f"Could not close Spark session for {self._source}"
        ) from error

    def _java(self, error: JavaObject) -> bool:
        current = error
        while current is not None:
            if current.getClass().getName() == self._JAVA_MEMORY:
                return True
            current = current.getCause()
        return False

    def _captured(self, error: CapturedException) -> bool:
        current = error
        while current is not None:
            if current.desc.partition(":")[0] == self._JAVA_MEMORY:
                return True
            current = current.cause
        return False
