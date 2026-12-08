import json
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql.types import LongType, StringType, StructField, StructType


def datatype(name: str):
    if name == "BIGINT":
        return LongType()
    if name == "STRING":
        return StringType()
    raise ValueError(f"Unsupported Spark data type {name}")


metadata = json.loads(Path("/opt/spark/work-dir/country.json").read_text())
table = metadata["tables"][0]
schema = StructType(
    [
        StructField(column["name"], datatype(column["data_type"]), True)
        for column in table["columns"]
    ]
)
countries = [
    line.split("\t", 1)
    for line in Path("/usr/share/zoneinfo/iso3166.tab").read_text().splitlines()
    if line and not line.startswith("#")
][:200]
rows = [
    (
        index,
        code,
        None,
        None,
        "ISO-3166",
        "2024-02-29",
        None,
        None,
        f"country:{code}",
        index,
        code,
        code,
        name,
        name,
        f"country-{code.lower()}",
        None,
    )
    for index, (code, name) in enumerate(countries, start=1)
]
spark = SparkSession.builder.appName("country-load").getOrCreate()
spark.sparkContext.setLogLevel("WARN")
path = f"hdfs://namenode:9000/tables/{table['table']}"
spark.createDataFrame(rows, schema).write.mode("overwrite").parquet(path)
loaded = spark.read.parquet(path)
count = loaded.count()
columns = loaded.columns
codes = loaded.select("iso2Code").distinct().count()
spark.stop()
if count != 200:
    raise RuntimeError(f"Country table contains {count} rows instead of 200")
if codes != 200:
    raise RuntimeError(f"Country table contains {codes} unique ISO codes instead of 200")
if columns != schema.names:
    raise RuntimeError("Country table columns differ from country.json")
print(f"Loaded {count} rows and {len(columns)} columns into {table['table']} at {path}")
