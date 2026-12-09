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

from domain.partitions.partition_patch import PartitionPatch
from domain.partitions.partition_value import ExplicitPartitionValue
from domain.partitions.partitions import Partitions
from domain.sql_identifier import SqlIdentifier
from domain.table import Table
from domain.table_patch import TablePatch
from domain.tablesample.table_sample_patch import TableSamplePatch
from domain.tablesample.table_sample_percent import TableSamplePercent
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
        return "SELECT COUNT(*) AS total FROM default.country_view"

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
class RecordedSql:
    """Сохраняет переданный сессии SQL."""

    _queries: list[str]

    def __init__(self, queries: list[str]) -> None:
        self._queries = queries

    def sql(self, query: str) -> object:
        self._queries.append(query)
        return object()


@final
class QualifiedAST:
    """Возвращает SQL с квалифицированным именем таблицы."""

    def sql(self) -> str:
        return "SELECT COUNT(*) AS total FROM parquet.country_view"


@final
class MissingAST:
    """Возвращает SQL к отсутствующей таблице."""

    def sql(self) -> str:
        return "SELECT COUNT(*) AS total FROM default.missing_country"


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
def table(tmp_path: Path) -> Iterator[str]:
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
        spark.sql(f"CREATE TABLE default.country_view USING PARQUET LOCATION '{path}'")
        yield "default.country_view"
    finally:
        spark.stop()


@pytest.fixture(scope="function")
def partitioned_table(tmp_path: Path) -> Iterator[str]:
    path = tmp_path / "partitioned-countries"
    spark = (
        SparkSession.builder.master("local[1]")
        .appName("pyspark-session-partitioned-test-data")
        .config("spark.driver.host", "127.0.0.1")
        .getOrCreate()
    )
    try:
        spark.sql(
            "SELECT 'RU' AS code, '2026-12-08' AS part_1_day, "
            "'2026-12' AS part_1_month, '2026' AS part_1_year "
            "UNION ALL SELECT 'US', '2026-12-07', '2026-12', '2026'"
        ).write.partitionBy("part_1_year", "part_1_month", "part_1_day").parquet(
            str(path)
        )
        spark.sql(
            "CREATE TABLE default.partitioned_country_view USING PARQUET "
            f"LOCATION '{path}'"
        )
        spark.sql("MSCK REPAIR TABLE default.partitioned_country_view")
        yield "default.partitioned_country_view"
    finally:
        spark.stop()


@pytest.fixture(scope="function")
def session(table: str):
    adapter = PySparkSession(table)
    adapter.open()
    yield adapter


def test_session_executes_ast_sql(session: PySparkSession) -> None:
    ast = TrackingAST()
    result = session.execute(ast)

    assert (result.columns(), result.rows(), ast.calls()) == (
        ("total",),
        ((2,),),
        1,
    ), "session did not return the AST SQL result"


def test_session_profiles_cached_table(session: PySparkSession) -> None:
    table = Table(
        SqlIdentifier("default"),
        SqlIdentifier("country_view"),
        (SqlIdentifier("code"),),
        Partitions((), ExplicitPartitionValue("unused")),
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
        SqlIdentifier("default"),
        SqlIdentifier("country_view"),
        (SqlIdentifier("code"),),
        Partitions((), ExplicitPartitionValue("unused")),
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


def test_session_caches_selected_table_partition(partitioned_table: str) -> None:
    session = PySparkSession(partitioned_table)
    table = Table(
        SqlIdentifier("default"),
        SqlIdentifier("partitioned_country_view"),
        (SqlIdentifier("code"),),
        Partitions(
            (
                SqlIdentifier("part_1_year"),
                SqlIdentifier("part_1_month"),
                SqlIdentifier("part_1_day"),
            ),
            ExplicitPartitionValue("2026-12-08"),
        ),
    )
    layout = CacheLayout(table, SqlIdentifier("cached_partitioned_country_view"))
    selection = table.partitions.selection()
    session.open()
    session.execute(PartitionPatch(layout.ast(), selection).ast())
    result = session.execute(TablePatch(TrackingAST(), layout.name()).ast())
    rows = result.rows()
    session.execute(layout.drop())

    assert (
        selection.column().sql(),
        selection.value(),
        rows,
    ) == (
        "part_1_day",
        "2026-12-08",
        ((1,),),
    ), "session cached rows outside the selected partition"


def test_session_translates_python_memory_error() -> None:
    session = PySparkSession("default.country_view")
    error = MemoryError("python memory exhausted")
    session._sessions.append(FailedSql(error))

    with pytest.raises(EngineMemoryError) as raised:
        session.execute(TrackingAST())

    assert raised.value.__cause__ is error, "Python memory error was not classified"


def test_session_executes_table_sql_without_rewriting() -> None:
    queries: list[str] = []
    session = PySparkSession("parquet.country_view")
    session._sessions.append(RecordedSql(queries))

    session.execute(QualifiedAST())

    assert queries == [QualifiedAST().sql()], "session rewrote the table SQL"


def test_session_translates_exact_java_out_of_memory_error() -> None:
    session = PySparkSession("default.country_view")
    error = Py4JJavaError("Spark call failed", JavaException())
    session._sessions.append(FailedSql(error))

    with pytest.raises(EngineMemoryError) as raised:
        session.execute(TrackingAST())

    assert raised.value.__cause__ is error, "JVM out of memory error was not classified"


def test_session_translates_unknown_exception_with_exact_java_marker() -> None:
    session = PySparkSession("default.country_view")
    error = UnknownException("java.lang.OutOfMemoryError", None, None)
    session._sessions.append(FailedSql(error))

    with pytest.raises(EngineMemoryError) as raised:
        session.execute(TrackingAST())

    assert (
        raised.value.__cause__ is error
    ), "UnknownException JVM marker was not classified"


def test_session_translates_captured_unknown_exception() -> None:
    session = PySparkSession("default.country_view")
    error = CapturedMemory()
    session._sessions.append(FailedSql(error))

    with pytest.raises(EngineMemoryError) as raised:
        session.execute(TrackingAST())

    assert raised.value.__cause__ is error, "Captured JVM marker was not classified"


def test_session_does_not_classify_generic_memory_phrases() -> None:
    session = PySparkSession("default.country_view")
    error = UnknownException("out of memory", None, None)
    session._sessions.append(FailedSql(error))

    with pytest.raises(EngineError) as raised:
        session.execute(TrackingAST())

    assert type(raised.value) is EngineError, "generic memory phrase was classified"


def test_session_rejects_repeated_open() -> None:
    session = PySparkSession("default.country_view")
    session.open()
    with pytest.raises(EngineError) as error:
        session.open()
    session.close()

    assert "already open" in str(error.value), "session accepted a repeated open"


def test_session_rejects_execute_before_open(table: str) -> None:
    session = PySparkSession(table)
    with pytest.raises(EngineError) as error:
        session.execute(TrackingAST())

    assert "not open" in str(error.value), "session executed before opening"


def test_session_allows_double_close() -> None:
    session = PySparkSession("default.country_view")
    session.open()
    session.close()
    result = session.close()

    assert result is None, "session did not allow repeated close"


def test_session_closes_after_missing_table() -> None:
    session = PySparkSession("default.missing_country")
    session.open()
    with pytest.raises(EngineError) as error:
        session.execute(MissingAST())
    result = session.close()

    assert (
        isinstance(error.value.__cause__, PySparkException) and result is None
    ), "missing table did not preserve a closable Spark session"


def test_session_uses_datanode_hostname(session: PySparkSession) -> None:
    spark = SparkSession.getActiveSession()

    assert (
        spark is not None
        and spark.conf.get("spark.hadoop.dfs.client.use.datanode.hostname") == "true"
    ), "session did not enable DataNode hostname use"


def test_session_does_not_create_views(session: PySparkSession) -> None:
    spark = SparkSession.getActiveSession()

    assert spark is not None and not spark.catalog.listTables(
        "global_temp"
    ), "session created a temporary view"
