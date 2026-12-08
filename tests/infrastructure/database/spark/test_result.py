from typing import final

import pytest
from pyspark.errors import PySparkException

from infrastructure.database.spark.result import PySparkResult
from use_case.profiling.engine import EngineError


@final
class BrokenDataFrame:
    """Имитирует отложенную ошибку чтения результата PySpark."""

    columns = ("total",)

    def collect(self) -> list[object]:
        raise PySparkException("collect failed")


def test_result_normalizes_delayed_spark_failure() -> None:
    result = PySparkResult(BrokenDataFrame(), "hdfs://warehouse/table")
    with pytest.raises(EngineError) as error:
        result.rows()

    assert isinstance(
        error.value.__cause__, PySparkException
    ) and "hdfs://warehouse/table" in str(
        error.value
    ), "result exposed a delayed Spark failure"
