from pyspark.sql import SparkSession

spark = SparkSession.builder.appName("hdfs-check").getOrCreate()
spark.sparkContext.setLogLevel("WARN")
path = "hdfs://namenode:9000/tmp/profiling-spark-check"
spark.range(7).write.mode("overwrite").parquet(path)
count = spark.read.parquet(path).count()
spark.stop()
if count != 7:
    raise RuntimeError(f"Spark read {count} rows from HDFS instead of 7")
print("Spark successfully wrote to and read from HDFS")
