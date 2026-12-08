from collections.abc import Iterator
from pathlib import Path
from typing import final

import pytest
from py4j.protocol import Py4JJavaError
from pyspark.errors import PySparkException, UnknownException
from pyspark.errors.exceptions.captured import (
    UnknownException as CapturedUnknownException,
)
from pyspark.sql import SparkSession

from domain.sql_identifier import SqlIdentifier
from domain.table import Table
from domain.table_patch import TablePatch
from domain.table_sample_patch import TableSamplePatch
from domain.table_sample_percent import TableSamplePercent
from infrastructure.database.spark.session import PySparkSession
from use_case.profiling.cache_layout import CacheLayout
from use_case.profiling.engine import EngineError, EngineMemoryError


@final
class TrackingAST:
    """Сохраняет число обращений к SQL-представлению запроса."""

    _calls: int

    def __init__(self) -> None:
        self._calls = 0

    def sql(self) -> str:
        self._calls += 1
        return "SELECT COUNT(*) AS total FROM global_temp.country_view"

    def calls(self) -> int:
        return self._calls


@final
class FailedSql:
    """Поднимает переданную ошибку вместо выполнения SQL."""

    _error: Exception

    def __init__(self, error: Exception) -> None:
        self._error = error

    def sql(self, query: str) -> None:
        raise self._error


@final
class JavaClass:
    """Предоставляет полное имя JVM-класса для Py4J ошибки."""

    def getName(self) -> str:
        return "java.lang.OutOfMemoryError"


@final
class JavaException:
    """Предоставляет класс JVM-исключения."""

    _target_id = "o0"

    def getClass(self) -> JavaClass:
        return JavaClass()

    def getCause(self) -> None:
        return None

    def __str__(self) -> str:
        return "out of memory"


@final
class CapturedMemory(CapturedUnknownException):
    """Подменяет преобразованную PySpark ошибку памяти JVM."""

    def __init__(self) -> None:
        Exception.__init__(self, "java.lang.OutOfMemoryError")
        self.desc = "java.lang.OutOfMemoryError"
        self.stackTrace = ""
        self.cause = None
        self._origin = None


@pytest.fixture(scope="function")
def parquet_path(tmp_path: Path) -> Iterator[Path]:
    path = tmp_path / "countries"
    spark = (
        SparkSession.builder.master("local[1]")
        .appName("pyspark-session-test-data")
        .config("spark.driver.host", "127.0.0.1")
        .getOrCreate()
    )
    try:
        spark.sql("SELECT 'RU' AS code UNION ALL SELECT 'US' AS code").write.parquet(
            str(path)
        )
        yield path
    finally:
        spark.stop()


@pytest.fixture(scope="function")
def session(parquet_path: Path):
    adapter = PySparkSession(str(parquet_path), SqlIdentifier("country_view"))
    adapter.open()
    try:
        yield adapter
    finally:
        adapter.close()


def test_session_executes_ast_sql(session: PySparkSession) -> None:
    ast = TrackingAST()
    result = session.execute(ast)

    assert (result.columns(), result.rows(), ast.calls()) == (
        ("total",),
        ((2,),),
        1,
    ), "session did not return the AST SQL result"


def test_session_profiles_cached_global_view(session: PySparkSession) -> None:
    table = Table(
        SqlIdentifier("global_temp"),
        SqlIdentifier("country_view"),
        (SqlIdentifier("code"),),
        (),
    )
    layout = CacheLayout(table, SqlIdentifier("cached_country_view"))
    session.execute(layout.ast())
    ast = TablePatch(
        TrackingAST(),
        layout.name(),
    ).ast()
    result = session.execute(ast)
    session.execute(layout.drop())

    assert (result.columns(), result.rows()) == (
        ("total",),
        ((2,),),
    ), "profile query did not read both rows from the cache"


def test_session_executes_cache_tablesample(session: PySparkSession) -> None:
    table = Table(
        SqlIdentifier("global_temp"),
        SqlIdentifier("country_view"),
        (SqlIdentifier("code"),),
        (),
    )
    layout = CacheLayout(table, SqlIdentifier("sampled_country_view"))
    sampled = TableSamplePatch(layout.ast(), TableSamplePercent(100.0)).ast()
    session.execute(sampled)
    result = session.execute(TablePatch(TrackingAST(), layout.name()).ast())
    session.execute(layout.drop())

    assert (result.columns(), result.rows()) == (
        ("total",),
        ((2,),),
    ), "session did not execute CACHE TABLE with TABLESAMPLE"


def test_session_translates_python_memory_error() -> None:
    session = PySparkSession("countries.parquet", SqlIdentifier("country_view"))
    error = MemoryError("python memory exhausted")
    session._sessions.append(FailedSql(error))

    with pytest.raises(EngineMemoryError) as raised:
        session.execute(TrackingAST())

    assert raised.value.__cause__ is error, "Python memory error was not classified"


def test_session_translates_exact_java_out_of_memory_error() -> None:
    session = PySparkSession("countries.parquet", SqlIdentifier("country_view"))
    error = Py4JJavaError("Spark call failed", JavaException())
    session._sessions.append(FailedSql(error))

    with pytest.raises(EngineMemoryError) as raised:
        session.execute(TrackingAST())

    assert raised.value.__cause__ is error, "JVM out of memory error was not classified"


def test_session_translates_unknown_exception_with_exact_java_marker() -> None:
    session = PySparkSession("countries.parquet", SqlIdentifier("country_view"))
    error = UnknownException("java.lang.OutOfMemoryError", None, None)
    session._sessions.append(FailedSql(error))

    with pytest.raises(EngineMemoryError) as raised:
        session.execute(TrackingAST())

    assert (
        raised.value.__cause__ is error
    ), "UnknownException JVM marker was not classified"


def test_session_translates_captured_unknown_exception() -> None:
    session = PySparkSession("countries.parquet", SqlIdentifier("country_view"))
    error = CapturedMemory()
    session._sessions.append(FailedSql(error))

    with pytest.raises(EngineMemoryError) as raised:
        session.execute(TrackingAST())

    assert raised.value.__cause__ is error, "Captured JVM marker was not classified"


def test_session_does_not_classify_generic_memory_phrases() -> None:
    session = PySparkSession("countries.parquet", SqlIdentifier("country_view"))
    error = UnknownException("out of memory", None, None)
    session._sessions.append(FailedSql(error))

    with pytest.raises(EngineError) as raised:
        session.execute(TrackingAST())

    assert type(raised.value) is EngineError, "generic memory phrase was classified"


def test_session_rejects_repeated_open(session: PySparkSession) -> None:
    with pytest.raises(EngineError) as error:
        session.open()

    assert "already open" in str(error.value), "session accepted a repeated open"


def test_session_rejects_execute_before_open(parquet_path: Path) -> None:
    session = PySparkSession(str(parquet_path), SqlIdentifier("country_view"))
    with pytest.raises(EngineError) as error:
        session.execute(TrackingAST())

    assert "not open" in str(error.value), "session executed before opening"


def test_session_allows_double_close(session: PySparkSession) -> None:
    session.close()
    result = session.close()

    assert result is None, "session did not allow repeated close"


def test_session_closes_after_failed_open(tmp_path: Path) -> None:
    session = PySparkSession(
        str(tmp_path / "missing.parquet"), SqlIdentifier("country_view")
    )
    with pytest.raises(EngineError) as error:
        session.open()
    result = session.close()

    assert (
        isinstance(error.value.__cause__, PySparkException) and result is None
    ), "failed open did not preserve a closable Spark session"


def test_session_uses_datanode_hostname(session: PySparkSession) -> None:
    spark = SparkSession.getActiveSession()

    assert (
        spark is not None
        and spark.conf.get("spark.hadoop.dfs.client.use.datanode.hostname") == "true"
    ), "session did not enable DataNode hostname use"
