import pytest

from infrastructure.database.spark import errors
from infrastructure.database.spark.errors import PySparkErrors
from use_case.profiling.engine import EngineMemoryError


def test_errors_translate_python_memory_failure() -> None:
    error = MemoryError("memory exhausted")

    with pytest.raises(EngineMemoryError) as raised:
        PySparkErrors("default.countries").memory(error)

    assert raised.value.__cause__ is error, "Python memory failure was not translated"


def test_errors_keep_java_memory_marker_inside_class() -> None:
    assert (
        not hasattr(errors, "_JAVA_MEMORY")
        and PySparkErrors._JAVA_MEMORY == "java.lang.OutOfMemoryError"
    ), "Java memory marker remained outside the error class"
