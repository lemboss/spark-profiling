# Hadoop для Spark

Кластер HDFS запускается командой:

```shell
docker compose up -d namenode datanode
```

Spark-контейнер должен входить в сеть `profiling-hadoop` и использовать адрес
`hdfs://namenode:9000`. Проверка реального чтения и записи через Spark запускается
командой:

```shell
docker compose --profile test run --rm spark-check
```

Хостовый PySpark использует `hdfs://localhost:9000`; адрес DataNode для него —
`localhost:9866`. Контейнерный Spark использует `hdfs://namenode:9000` и внутренний
IP DataNode в сети `profiling-hadoop`.

Создание таблицы из схемы `country.json` и загрузка 200 стран:

```shell
docker compose --profile data run --rm country-load
```

Таблица сохраняется в Parquet по адресу
`hdfs://namenode:9000/tables/com_sbt_bm_ucp_common_model_dictionary_Country`.

Веб-интерфейс NameNode доступен по адресу <http://localhost:9870>.

Остановка контейнеров без удаления данных:

```shell
docker compose down
```

Именованные тома `profiling_hadoop-name` и `profiling_hadoop-data` сохраняют
данные между запусками.
