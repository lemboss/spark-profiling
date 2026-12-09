# Архитектура профилирования данных

Документ описывает целевую архитектуру профилирования. Единица работы в ней — назначение конкретному атрибуту конкретного класса метрики.

Аналитик получает результат профилирования.

## Основные принципы

- На вход поступает json (Pydantic-модель) с источниками, метаинформацией об атрибутах и идентификаторами метрик, которые нужно рассчитать для каждого атрибута.
- Идентификатор метрики преобразуется в класс доменной метрики на границе приложения.
- До передачи в метрику Pydantic-модель нормализуется и преобразуется в доменные `Table` и `Attribute`.
- Система не выбирает наборы метрик через предопределённые профили. Вызывающая сторона явно задаёт нужные метрики.
- Каждая пара «атрибут — метрика» обязательно проверяется на совместимость.
- При первой недопустимой метрике дальнейшие проверки и генерация SQL прекращаются.
- AST запросов создаются только после успешной проверки всех метрик.
- `EngineProtocol` открывается только после создания полного списка AST метрик.
- Для каждой уникальной таблицы создаётся и материализуется отдельный кеш среза данных.
- Все запросы метрик выполняются последовательно через `EngineProtocol` только над успешно созданными кешами.
- Каждый выполненный AST возвращает `QueryResultProtocol`, который преобразуется в `MetricResponse`; ответы накапливаются в порядке выполнения.
- При ошибке `Profiling` удаляет созданные кеши, закрывает `EngineProtocol` и поднимает ошибку вместе с накопленными `MetricResponse`.

## Входные данные

- `attributes` — список атрибутов;
- `tables` — список таблиц и их полей партиции;
- для каждой доменной `Table` через Python API обязательно передаётся правило выбора значения партиции;
- для каждого атрибута: `schema`, `table`, `attribute`, обязательный `data_type`, признаки `is_pk`, `is_system` и другая доступная метаинформация;
- `metrics` каждого атрибута — один или несколько строковых идентификаторов метрик, которые требуется рассчитать;
- `relations` — список связей между таблицами.

Для связей передаются родительские схема, таблица и атрибут — `parent_schema`, `parent_table`, `parent_column` — и дочерние схема, таблица и атрибут — `child_schema`, `child_table`, `child_column`.

Концептуальная модель входа:

```json
{
  "tables": [
    {
      "schema": "analytics",
      "table": "payments",
      "partitions": ["report_year", "report_month", "report_day"]
    }
  ],
  "attributes": [
    {
      "schema": "analytics",
      "table": "payments",
      "attribute": "amount",
      "data_type": "DECIMAL(18, 2)",
      "is_pk": false,
      "is_system": false,
      "metrics": [
        "null_count",
        "min",
        "max"
      ]
    }
  ],
  "relations": [
    {
      "parent_schema": "analytics",
      "parent_table": "payments",
      "parent_column": "client_id",
      "child_schema": "analytics",
      "child_table": "clients",
      "child_column": "client_id"
    }
  ]
}
```

## Выходные данные

Успешное профилирование возвращает упорядоченный `tuple[MetricResponse, ...]`. Порядок ответов совпадает с порядком выполнения AST метрик. Ответы от служебных AST создания и удаления кешей в результат не включаются.

Один `MetricResponse` представляет три формы результата без дополнительных классов:

| Форма | Представление | Примеры |
|---|---|---|
| Скаляр | Одна колонка и одна строка | `NULL_COUNT`, `SUM`, `MIN`, `MAX`, `AVG` |
| Составная строка | Несколько колонок и одна строка | Перцентили `p01...p99` |
| Таблица | Несколько колонок и несколько строк | Частоты, дубли, ссылочная целостность |

Объект сценария:

```python
from typing import final

from immutable import immutable


@final
@immutable
class MetricResponse:
    """Результат метрики с формой данных и фактическим срезом."""

    metric: Metric
    columns: tuple[str, ...]
    rows: tuple[tuple[object, ...], ...]
    selection: Partition | TableSamplePercent

    def value(self) -> object:
        if len(self.columns) != 1 or len(self.rows) != 1:
            raise ValueError("Metric response is not scalar")
        return self.rows[0][0]
```

`metric` содержит исходный `Attribute`, поэтому из ответа однозначно получаются идентификатор метрики, схема, таблица и атрибут. `selection` содержит:

- выбранную колонку и фактически использованное значение партиции, если кеш построен через `PartitionPatch`;
- фактически использованный `TableSamplePercent`, если кеш построен через `TableSamplePatch`.

Для таблицы с партициями `selection` имеет вид `{"kind": "partition", "column": "report_day", "value": "2026-12-08"}`. Для таблицы без партиций он содержит фактический процент `TABLESAMPLE`.

Пример скалярного ответа после сериализации:

```json
{
  "metric": "null_count",
  "schema": "analytics",
  "table": "payments",
  "attribute": "amount",
  "columns": ["value"],
  "rows": [[17]],
  "selection": {
    "kind": "partition",
    "column": "report_day",
    "value": "2026-12-08"
  }
}
```

Пример составного ответа:

```json
{
  "metric": "percentiles",
  "schema": "analytics",
  "table": "payments",
  "attribute": "amount",
  "columns": ["p01", "p05", "p25", "p50", "p75", "p95", "p99"],
  "rows": [[1.2, 2.1, 10.0, 18.4, 31.2, 90.5, 140.8]],
  "selection": {
    "kind": "partition",
    "column": "report_day",
    "value": "2026-12-08"
  }
}
```

Пример табличного ответа:

```json
{
  "metric": "frequency",
  "schema": "analytics",
  "table": "payments",
  "attribute": "status",
  "columns": ["value", "freq_count", "rn_asc", "rn_desc"],
  "rows": [
    ["success", 1200, 3, 1],
    ["failed", 140, 2, 2]
  ],
  "selection": {
    "kind": "partition",
    "column": "report_day",
    "value": "2026-12-08"
  }
}
```

`Decimal` сериализуется строкой без потери точности. `DATE` и `TIMESTAMP` сериализуются в ISO 8601. SQL, имя кеша, пользователь и идентификатор вызывающей сессии в `MetricResponse` не включаются: SQL и кеш являются диагностическими деталями, а пользовательский контекст относится к логированию.

При ошибке поднимается `ProfilingError`. Он содержит исходную причину и успешно накопленный до ошибки `tuple[MetricResponse, ...]`. Поэтому выполненные метрики не теряются, но ошибка не маскируется успешным ответом.

## Объём анализируемых данных

- Каждая уникальная таблица, к которой обращаются запросы метрик, читается через отдельный кеш среза по партиции либо, если партиций нет, через `TABLESAMPLE`.
- В кеш попадают только атрибуты таблицы, переданные во входном запросе; `SELECT *` не используется.
- Повторные обращения к одной таблице в рамках запуска используют один кеш.
- При обращении к нескольким таблицам, включая проверки ссылочной целостности, для каждой таблицы создаётся свой кеш.
- Исходные таблицы читаются при создании кешей, после чего запросы метрик обращаются только к именам кешей.
- Все рассчитанные значения относятся к фактически закешированным срезам, включая `TOTAL_ROWS`, дубли и результаты проверок целостности.

## Классификация колонок

Типы сравниваются без учёта регистра и параметров: `VARCHAR(50)` → `VARCHAR`, `DECIMAL(38,16)` → `DECIMAL`.

| Категория | Типы |
|---|---|
| Числовые | `TINYINT`, `SMALLINT`, `INT`, `INTEGER`, `BIGINT`, `FLOAT`, `DOUBLE`, `REAL`, `DECIMAL`, `NUMERIC` |
| Строковые | `STRING`, `VARCHAR`, `CHAR`, `CHARACTER`, `TEXT`, `CLOB` |
| Дата/время | Типы с префиксом `DATE` или `TIMESTAMP`; для строковых колонок — имена с префиксом или окончанием `date`, `dttm`, `dt`, `time`, `timestamp` без учёта регистра |
| Логические | `BOOLEAN` |
| Прочие | Типы, не попавшие в категории выше |

## Техническая колонка
...


## Реестр метрик и алгоритмов расчёта

Зерно реестра — одна метрика и алгоритм её расчёта. Исторические названия групп сохранены для трассировки требований и текущего кода, но эти группы не являются сущностями целевой runtime-архитектуры.

Строки с областью всей таблицы или связи (`TOTAL_ROWS`, полные дубли, проверки целостности) сохранены как предметные требования. Они не запускаются автоматически: для включения в целевой процесс им должен быть явно передан класс метрики и соответствующая метаинформация цели.

| Метрика | Историческая группа | Доступна для атрибутов / признаков | Алгоритм расчёта | Что подтверждает источник | Источник |
|---|---|---|---|---|---|
| `TOTAL_ROWS` | `base_statistics` | `data_type`: любой; `is_system`: любой; `is_pk`: любой; `name`: любой | `COUNT(*)` по профилируемой таблице | Код задаёт SQL; описание фиксирует, что метрика включается всегда | `profiling_sql/profiles.py:45` |
| `{COL}_NULL_COUNT` | `base_statistics` | `data_type`: любой; `is_system=False`; `name` не начинается с `ctl_`; `is_pk`: любой; суффикс `id`/`sid`/`guid` допускается | `SUM(CASE WHEN col IS NULL THEN 1 ELSE 0 END)` | Классификатор определяет system-колонки; генератор добавляет вычисление | `profiling_sql/metadata.py:81-94`; `profiling_sql/profiles.py:47-57` |
| `{COL}_UNIQUE_COUNT` | `base_statistics` | `data_type`: любой; `is_system=False`; `name` не начинается с `ctl_`; `is_pk`: любой; суффикс `id`/`sid`/`guid` допускается | `COUNT(DISTINCT col)`; `NULL` не учитывается | Генератор добавляет метрику до исключения идентификаторов | `profiling_sql/profiles.py:47-61` |
| `{COL}_SUM` | `base_statistics` | `data_type ∈ {TINYINT, SMALLINT, INT, INTEGER, BIGINT, FLOAT, DOUBLE, REAL, DECIMAL, NUMERIC}`; `is_system=False`; `is_pk=False`; имя не `ctl_*` и не оканчивается на `id`/`sid`/`guid` | `SUM(value)`, где целочисленный `value = CAST(col AS DOUBLE)` | Классификатор относит тип к числовым; генератор задаёт CAST и `SUM` | `profiling_sql/metadata.py:81-94`; `profiling_sql/profiles.py:62-75` |
| `{COL}_MIN`, `{COL}_MAX` (числа) | `base_statistics` | `data_type ∈ {TINYINT, SMALLINT, INT, INTEGER, BIGINT, FLOAT, DOUBLE, REAL, DECIMAL, NUMERIC}`; `is_system=False`; `is_pk=False`; имя не `ctl_*` и не оканчивается на `id`/`sid`/`guid` | `MIN(value)` / `MAX(value)`; для целых типов используется `CAST(col AS DOUBLE)` | Реализованный блок числовых вычислений | `profiling_sql/profiles.py:62-75` |
| `{COL}_AVG` | `base_statistics` | `data_type ∈ {TINYINT, SMALLINT, INT, INTEGER, BIGINT, FLOAT, DOUBLE, REAL, DECIMAL, NUMERIC}`; `is_system=False`; `is_pk=False`; имя не `ctl_*` и не оканчивается на `id`/`sid`/`guid` | `ROUND(AVG(value), 4)` | Код фиксирует округление | `profiling_sql/profiles.py:62-75` |
| `{COL}_STDDEV` | `base_statistics` | `data_type ∈ {TINYINT, SMALLINT, INT, INTEGER, BIGINT, FLOAT, DOUBLE, REAL, DECIMAL, NUMERIC}`; `is_system=False`; `is_pk=False`; имя не `ctl_*` и не оканчивается на `id`/`sid`/`guid` | `ROUND(STDDEV(value), 4)` | Код фиксирует округление | `profiling_sql/profiles.py:62-75` |
| `{COL}_MIN`, `{COL}_MAX` (даты) | `base_statistics` | `data_type` начинается с `DATE` или `TIMESTAMP`; `is_system=False`; `is_pk=False`; имя не `ctl_*` и не оканчивается на `id`/`sid`/`guid` | `MIN(col)` / `MAX(col)` | Классификатор задаёт тип даты; генератор использует границы без CAST | `profiling_sql/metadata.py:81-90`; `profiling_sql/profiles.py:77-80` |
| `{COL}_MIN`, `{COL}_MAX` (строка-дата) | `base_statistics` | `data_type ∈ {STRING, VARCHAR, CHAR, CHARACTER, TEXT, CLOB}`; `is_system=False`; `is_pk=False`; `name` оканчивается на `date`/`dttm`/`dt`/`time`/`timestamp`, не начинается с `ctl_` и не оканчивается на `id`/`sid`/`guid` | `MIN(CAST(col AS TIMESTAMP))` / `MAX(CAST(col AS TIMESTAMP))` | Суффиксы имени и ветка классификатора; генератор применяет CAST | `profiling_sql/metadata.py:12-14, 81-92`; `profiling_sql/profiles.py:81-84` |
| `p01`, `p05`, `p25`, `p50`, `p75`, `p95`, `p99` | `numeric_statistics` | `data_type ∈ {TINYINT, SMALLINT, INT, INTEGER, BIGINT, FLOAT, DOUBLE, REAL, DECIMAL, NUMERIC}`; `is_pk=False`; имя не оканчивается на `id`/`sid`/`guid`; `is_system`: любой | Точки: `0.01`, `0.05`, `0.25`, `0.50`, `0.75`, `0.95`, `0.99`; `DECIMAL` и `NUMERIC` приводятся к `DOUBLE` | Документы определяют типы, приоритеты признаков, точки и CAST; отдельного генератора пока нет | `spec_raw.md:99, 105` |
| `freq_count`, `rn_asc`, `rn_desc` | `frequency_analysis` | `data_type ∈ {STRING, VARCHAR, CHAR, CHARACTER, TEXT, CLOB, TINYINT, SMALLINT, INT, INTEGER, BIGINT}`; `is_system=False`; `is_pk=False`; имя не начинается с `ctl_`, не оканчивается на `id`/`sid`/`guid` и не оканчивается на `date`/`dttm`/`dt`/`time`/`timestamp` | `GROUP BY col, CAST(col AS STRING)` → `COUNT(*)` → `ROW_NUMBER`; `NULL` исключается; top-20 и bottom-20 | Rule 11 задаёт исключения; raw-спецификация — типы и SQL-алгоритм; отдельного генератора пока нет | `spec.md:31`; `spec_raw.md:40-44, 59-63, 101` |
| `rows_total` | `integrity_checks` | `relations` не пуст; выбраны атрибуты из ≥2 таблиц; таблицы связаны прямым или транзитивным путём; `data_type`: любой | Число строк главной таблицы в проверке связей | Документы определяют условия включения и поле результата | `spec.md:29` |
| `<alias>__<col>_null_count` | `integrity_checks` | `relations` не пуст; атрибут входит в выбранные поля или поля соединения; `data_type`: любой | Количество `NULL` в выбранных атрибутах и ключах соединения | Документы задают шаблон имени и состав атрибутов | `spec.md:29` |
| `<alias>__<col>_duplicate_count` | `integrity_checks` | `relations` не пуст; атрибут является PK либо полем соединения; `data_type`: любой | `COUNT(*) - COUNT(DISTINCT col)` | Документы задают шаблон имени, область и формулу | `spec.md:29` |
| `missing_in_<alias>` | `integrity_checks` | `relations` не пуст; для каждой вошедшей в запрос связи `parent → child`; `data_type` ключей: любой | Количество «сирот» через `LEFT JOIN` | Документы задают шаблон имени и алгоритм поиска сирот | `spec.md:29` |

`referential_integrity` не имеет скалярной метрики: это `INNER JOIN`-выборка связанных записей. Служебные имена `NOT_NULL_COUNT`, `CARDINALITY` и `PK_CANDIDATE` упомянуты только как поддерживаемые парсером суффиксы, но в этой версии генератором не формируются (`spec_raw.md:139`).

## Общие соглашения для метрик

Реестр метрик является единственным источником правил допустимости и алгоритмов расчёта. Формулы метрик в других разделах не дублируются.

- Тип атрибута нормализуется до проверки допустимости метрики.
- Экземпляр метрики получает нормализованный `Attribute` и не работает с Pydantic-моделью.
- Метрика отвечает за приведение типов, обработку `NULL`, округление, формат результата и AST своего SQL-запроса в соответствии с реестром.
- `Profiling` не содержит правил отдельной метрики. Подстановка имени кеша выполняется объектом `TablePatch`.
- Имена скалярных результатов имеют вид `{COL}_{METRIC}`, например `CNT_SUM` и `ENDDATE_MIN`. Метрики с табличным результатом используют формат, указанный в реестре.
- Каждый результат сохраняет связь с исходным атрибутом и классом метрики.
- Значение метрики рассчитывается только по кешу таблицы её атрибута.

## Ссылочная целостность

При наличии связей могут быть явно запрошены соответствующие классы метрик и запросов:

- `referential_integrity` («Проверка ссылочной целостности»): `INNER JOIN` с выбранными атрибутами и ключами связанных таблиц;
- `integrity_checks` («Контроль ссылочной целостности»): число строк выборки главной таблицы (`rows_total`), `NULL` у выбранных атрибутов и ключей (`<alias>__<col>_null_count`), дубли PK и ключей (`<alias>__<col>_duplicate_count = COUNT(*) − COUNT(DISTINCT)`), отсутствующие соответствия через `LEFT JOIN` (`missing_in_<alias>`).

Исторические имена `referential_integrity` и `integrity_checks` сохранены как идентификаторы поведения, но не создают сущность профиля.

Используется схема главной таблицы, псевдонимы `t1..tN`; имена колонок в `SELECT` и `JOIN` приводятся к нижнему регистру. Имена таблиц сопоставляются без учёта регистра и попадают в SQL как в фактах.

Выбранные таблицы соединяются по прямым связям, затем через общего соседа. При отсутствии связи и общего соседа применяется `CROSS JOIN` с таблицей и её соседями. Для каждой таблицы берутся не более 3 соседей, при избытке — самые часто упоминаемые в фактах. Всего в запросе не более 4 таблиц; превышение отбрасывается с записью в лог.

Если `relations` пуст или соединение не удалось построить, вычисления ссылочной целостности пропускаются. Причина пропуска возвращается в JSON-ответе.

## Граница схемы и домена

Pydantic используется только во входной схеме. Модель запрещает неизвестные поля, не допускает изменение после создания и хранит коллекции в `tuple`.

После проверки Pydantic-модель не передаётся в `domain`. Методы граничной модели группируют переданные атрибуты по таблицам и создают нормализованные `Table` и `Attribute`; отдельная сущность-нормализатор не вводится. `Table` сохраняет имена переданных атрибутов в исходном порядке без повторов.

Поля партиции хранятся только в `tables[].partitions`. Каждая `Table` обязательно получает `PartitionValue`: `YesterdayPartitionValue` либо `ExplicitPartitionValue`; `None` не используется. Для таблицы без полей партиции правило обязательно как часть `Table`, но его значение не вычисляется и не применяется. `Attribute` определяет принадлежность к партиции через свою `Table`, поэтому отдельный входной `is_partition` не нужен.

`PartitionValue` передаётся через Python API при создании `Table`, а не читается из входного JSON. `YesterdayPartitionValue` вычисляет вчерашнюю дату по локальной системной дате в формате `YYYY-MM-DD`. `ExplicitPartitionValue` хранит любую переданную непустую строку без дополнительной проверки формата. Если партиционных полей несколько, выбирается ровно одна колонка: первая по приоритету case-insensitive подстроки `day`, затем `month`, затем `year`; если совпадений нет — первое поле входного списка. При одинаковом приоритете сохраняется порядок входного списка.

`Table`, `Attribute` и остальные конкретные доменные объекты объявляются через `@final` и `@immutable` и содержат поведение, нужное метрикам и `Profiling`. Простые словари и структуры без методов в доменный контур не передаются.

Конкретная метрика получает уже нормализованный `Attribute`. Она не импортирует Pydantic и не повторяет нормализацию входных данных.

Рекомендуемое размещение:

```text
src/
    immutable.py
    profile_country.py
    domain/
        ast.py
        attribute.py
        partition.py
        partition_patch.py
        partition_value.py
        partitions.py
        relation.py
        relations/
            cardinality.py
        sql_identifier.py
        table.py
        table_patch.py
        table_sample_patch.py
        table_sample_percent.py
        metrics/
            metric.py
            null_count.py
            unique_count.py
    use_case/profiling/
        cache_layout.py
        engine.py
        metric_response.py
        profiling.py
        profiling_input.py  # будущая входная Pydantic-модель; файл пока не создаётся
        query_result.py
    infrastructure/database/spark/
        result.py
        session.py
```

В `domain/metrics` находятся контракт `Metric` и конкретные метрики. На верхнем уровне `domain` находятся `TableSamplePercent`, патчи, `Table`, `Attribute`, `Relation` и `AST`; `Cardinality` размещён в `domain/relations`. `Relation` явно хранит родительские и дочерние схему, таблицу и атрибут, а также строит направленное условие соединения по переданным псевдонимам. `Cardinality` допускает только `1:1` и `1:N` и сообщает, является ли дочерняя сторона множественной. В `use_case/profiling` находятся `Profiling`, `CacheLayout`, нейтральный `EngineProtocol`, `QueryResultProtocol`, неизменяемый `MetricResponse` и будущие входные Pydantic-модели сценария. Реализация движка на PySpark находится в `infrastructure/database/spark`; `use_case` от неё не зависит.

## Сущности и связи

```mermaid
flowchart LR
    Schema[Pydantic schema] --> Profiling[Profiling]
    Profiling --> Table[Table]
    Profiling --> Attribute[Attribute]
    Attribute --> Metric[Metric]
    Relation[Relation] --> Cardinality[Cardinality]
    Relation -->|parent| ParentAttribute[Родительский атрибут]
    Relation -->|child| ChildAttribute[Дочерний атрибут]

    Metric -->|is_allowed| Profiling
    Metric -->|ast| MetricAst[AST метрики]

    Table -->|переданные атрибуты| CacheLayout[CacheLayout]
    CacheLayout -->|ast| CacheAst[AST кеша]
    Table --> Partitions[Partitions]
    Partitions --> PartitionValue[PartitionValue]
    Partitions -->|выбранная колонка и значение| PartitionPatch[PartitionPatch]
    Profiling -->|нет партиций| TableSamplePercent[TableSamplePercent]
    TableSamplePercent -->|текущий процент| TableSamplePatch
    CacheAst --> PartitionPatch
    CacheAst --> TableSamplePatch

    PartitionPatch --> PatchedCacheAst[AST кеша со срезом]
    TableSamplePatch --> PatchedCacheAst
    Profiling --> EngineProtocol[EngineProtocol]
    PatchedCacheAst --> EngineProtocol

    MetricAst --> TablePatch[TablePatch]
    CacheLayout -->|cache name| TablePatch
    TablePatch --> PatchedMetricAst[AST метрики с кешем]
    PatchedMetricAst --> EngineProtocol
    EngineProtocol --> QueryResultProtocol[QueryResultProtocol]
    QueryResultProtocol --> MetricResponse[MetricResponse]
    MetricResponse --> Profiling
```

Основные ответственности компонентов:

| Компонент | Ответственность |
|---|---|
| `Table` | Неизменяемый доменный объект таблицы; хранит схему, имя, упорядоченные имена атрибутов и объект `Partitions` |
| `Attribute` | Неизменяемый доменный объект атрибута; хранит нормализованные метаданные и ссылку на `Table` |
| `Cardinality` | Хранит `1:1` или `1:N` и сообщает, является ли дочерняя сторона множественной |
| `Relation` | Хранит явные родительские и дочерние схему, таблицу и атрибут, кардинальность и строит направленное условие соединения |
| `AST` | Хранит неизменяемое дерево запроса; метод `sql() -> str` сериализует его в SQL в Spark-диалекте |
| `Metric` | Принимает `Attribute`, реализует `is_allowed()` и создаёт AST SQL-запроса метрики |
| `CacheLayout` | Принимает `Table`, создаёт уникальное имя кеша, AST удаления и AST создания кеша с явным `SELECT` только переданных атрибутов |
| `PartitionValue` | Обязательное правило значения партиции: `YesterdayPartitionValue` либо `ExplicitPartitionValue`; не применяется к таблице без партиций |
| `YesterdayPartitionValue` | Возвращает вчерашнюю локальную системную дату в формате `YYYY-MM-DD` |
| `ExplicitPartitionValue` | Возвращает заданную непустую строку без изменения |
| `Partitions` | Хранит поля и обязательный `PartitionValue`, выбирает одну колонку и фиксирует вычисленное значение в `Partition` |
| `PartitionPatch` | Принимает AST кеша и `Partition`, добавляет строковый фильтр `WHERE` и возвращает новый AST |
| `TableSamplePercent` | Создаётся только перед первой попыткой `TABLESAMPLE`, начинается с `1.0`, возвращает текущее значение как `float` и создаёт новый объект с вдвое меньшим значением |
| `TableSamplePatch` | Принимает AST кеша и `TableSamplePercent`, добавляет `TABLESAMPLE` с его текущим значением, возвращая новый AST |
| `TablePatch` | Принимает AST метрики и имя кеша, заменяет единственную таблицу запроса и возвращает новый AST |
| `EngineProtocol` | Открывает и закрывает движок, принимает AST, выполняет `ast.sql()` и возвращает `QueryResultProtocol` |
| `QueryResultProtocol` | Предоставляет колонки и строки сырого результата без зависимости от PySpark |
| `MetricResponse` | Представляет скалярный, составной или табличный результат одного AST метрики и сообщает фактический срез данных |
| `Profiling` | Предоставляет отдельные публичные методы для подготовки, проверки, кеширования, патча, выполнения и завершения; не объединяет процесс в один метод |

## Проверка допустимости метрик

После нормализации `Profiling` для каждой пары создаёт `metric = metric_class(attribute)`, затем вызывает `metric.is_allowed()`. Экземпляр уже хранит нормализованный `Attribute`. Правила совместимости находятся внутри `Metric`; `Profiling` не анализирует тип или признаки атрибута и не содержит таблицу разрешений.

Минимальный контракт метрики включает конструктор `metric(attribute)`, метод `is_allowed() -> bool` и метод `ast() -> AST`. Метод `is_allowed` возвращает `True`, если метрика разрешена для сохранённого в ней атрибута, и `False` в противном случае.

Проверка является отдельной фазой, которая останавливается на первой ошибке:

1. Метрики проверяются в порядке входного запроса.
2. При первом `False` поднимается ошибка, оставшиеся метрики не проверяются.
3. Пока проверка всего префикса до конца списка не завершена успешно, ни одна метрика не создаёт SQL.
4. При ошибке `EngineProtocol` не открывается и кеши не создаются.

```text
Неразрешенная метрика: атрибут={name=<имя>, data_type=<тип>, ...полная метаинформация}; метрика={class=<класс метрики>}
```

Ошибка должна содержать полную метаинформацию проблемного атрибута и однозначное имя класса метрики.

## Создание AST метрик

После успешной проверки всего списка `Profiling` вызывает `metric.ast()` у каждой метрики. AST полностью определяет вычисление метрики и содержит одну исходную таблицу атрибута.

Генерация является второй барьерной фазой: сначала должны быть успешно созданы все AST и собраны в упорядоченный `tuple[AST, ...]`. Только после этого открывается `EngineProtocol`. Частично созданный список не выполняется.

Из готового списка AST извлекается упорядоченное множество уникальных `Table`. После создания кеша каждой таблицы `TablePatch(ast, cache_name)` создаёт новую версию AST метрики с именем кеша вместо исходной таблицы. Другие части AST не изменяются.

## Подготовка и уменьшение кеша

После создания всех AST метрик `Profiling` открывает `EngineProtocol`. Для каждой уникальной `Table` создаётся один `CacheLayout`. Повторные обращения к таблице используют тот же `CacheLayout` и то же имя кеша.

`CacheLayout(table)` создаёт:

- уникальное имя `cache_<table>_<hash>`;
- базовый AST создания кеша из таблицы через явный `SELECT` переданных атрибутов;
- AST удаления созданного кеша.

Список `SELECT` строится методом `table.attributes()` и сохраняет порядок входного запроса. Атрибуты не добавляются неявно. Поле партиции может использоваться `PartitionPatch` в условии фильтрации, но попадает в `SELECT` кеша только тогда, когда оно присутствует среди переданных атрибутов. Пустой список атрибутов считается ошибкой до открытия `EngineProtocol`.

Хеш строится из схемы, имени таблицы и случайного идентификатора запуска. Например: `cache_payments_5bc70ab24d1f071c`.

Выбор среза выполняется внутри `Profiling`:

1. Если `table.partitions` не пуст, выбираются одна колонка и строковое значение из обязательного `PartitionValue`; `PartitionPatch` добавляет к базовому AST условие `WHERE` для этой пары. Такой кеш не использует `TABLESAMPLE`.
2. Если партиционный кеш не создан из-за `EngineMemoryError`, ошибка поднимается после очистки. Случайная выборка вместо партиции не запускается.
3. Если у таблицы нет полей партиции, сразу создаётся кеш через `TABLESAMPLE`. `PartitionValue` при этом не вычисляется.
4. Для первой и последующих попыток `TABLESAMPLE` используется `TableSamplePercent`, начиная со значения `1.0`.

Концептуальный SQL партиционного кеша для входного примера:

```sql
CACHE TABLE cache_payments AS
SELECT amount
FROM analytics.payments
WHERE report_day = '2026-12-08'
```

`TableSamplePercent` — неизменяемый объект. Начальное значение равно `1.0`. Метод `decrease()` не изменяет текущий объект, а возвращает новый с вдвое меньшим значением. Метод `value()` возвращает текущее значение как `float`:

Объект создаётся лениво только для таблицы без партиций. Для партиционной таблицы `TableSamplePercent` и `TableSamplePatch` не создаются, в том числе при `EngineMemoryError` партиционного кеша.

```python
from typing import Self, final

from immutable import immutable


@final
@immutable
class TableSamplePercent:
    """Процент выборки с последовательным уменьшением вдвое."""

    _value: float = 1.0

    def decrease(self) -> Self:
        return TableSamplePercent(self._value / 2.0)

    def value(self) -> float:
        return float(self._value)
```

`TableSamplePatch(ast, percent)` получает объект `TableSamplePercent` и использует `percent.value()`. Значение `1.0` означает `1 PERCENT`, `0.5` — `0.5 PERCENT`.

После каждой неуспешной попытки `TABLESAMPLE` из-за нехватки памяти `Profiling` удаляет неуспешный кеш. Если выполнено меньше 10 попыток, он присваивает `percent = percent.decrease()` и создаёт новый `TableSamplePatch`. Выполняется не более 10 попыток `TABLESAMPLE`; единственная попытка `PartitionPatch` в этот лимит не входит:

```text
1%, 0.5%, 0.25%, 0.125%, 0.0625%,
0.03125%, 0.015625%, 0.0078125%, 0.00390625%, 0.001953125%
```

Перед новой попыткой `Profiling` выполняет AST удаления неуспешного кеша. Любая ошибка, не связанная с нехваткой памяти, поднимается без повторов. Если кеш таблицы создать не удалось, AST метрик не выполняются, уже созданные кеши удаляются, а `EngineProtocol` закрывается.

После создания кеша `TablePatch(metric_ast, cache_layout.name())` заменяет единственную таблицу AST метрики именем кеша. Патч возвращает новый AST и не изменяет исходный.

Удаление кешей и закрытие `EngineProtocol` выполняются после успешного запуска и при любой ошибке. Кеши удаляются в обратном порядке создания до закрытия движка.

Если выполнение AST метрики завершается ошибкой, `Profiling` поднимает ошибку, содержащую исходную причину и уже накопленный `tuple[MetricResponse, ...]`.

## Полный процесс

```mermaid
flowchart TD
    A[Принять Pydantic schema] --> B[Создать Table и Attribute]
    B --> C[Создать Metric для каждого Attribute]
    C --> D[Вызывать is_allowed по порядку]
    D --> E{Метрика допустима}
    E -->|нет| F[Поднять ошибку допустимости]
    E -->|да| G{Остались метрики}
    G -->|да| D
    G -->|нет| H[Создать полный список AST метрик]
    H --> I[Открыть EngineProtocol]
    I --> J0[Создать CacheLayout для каждой Table]
    J0 --> J[Взять следующий CacheLayout]
    J --> K{У Table есть партиция}
    K -->|да| L[Выбрать колонку и значение]
    L --> Lp[Добавить WHERE через PartitionPatch]
    Lp --> L0[Выполнить партиционный AST один раз]
    L0 --> L1{Кеш создан}
    L1 -->|да| O{Остались CacheLayout}
    K -->|нет| M0
    M0 --> M[Применить TableSamplePatch]
    M --> N[Выполнить попытку TABLESAMPLE]
    N --> N0{Кеш создан}
    N0 -->|да| O
    O -->|да| J
    O -->|нет| R[Применить TablePatch к AST метрик]
    N0 -->|нет, память после TABLESAMPLE| N1{Выполнено 10 попыток}
    N1 -->|нет| N2[Удалить кеш и уменьшить процент]
    N2 --> M
    N1 -->|да| P[Удалить кеши и закрыть EngineProtocol]
    L1 -->|нет, EngineMemoryError или другая ошибка| P
    N0 -->|нет, другая ошибка| P
    P --> Q[Поднять ошибку кеша]
    R --> S[Выполнять AST метрик последовательно]
    S --> T{AST выполнен}
    T -->|да| U[Добавить MetricResponse]
    U --> V{Остались AST}
    V -->|да| S
    V -->|нет| W[Удалить кеши и закрыть EngineProtocol]
    W --> X[Вернуть накопленные MetricResponse]
    T -->|нет| Y[Удалить кеши и закрыть EngineProtocol]
    Y --> Z[Поднять ошибку с накопленными MetricResponse]
```


## Реализация Profiling

`Profiling` не должен быть объектом с одним монолитным методом полного запуска. Он предоставляет отдельный публичный метод для каждой фазы. Это позволяет оборачивать методы внешними декораторами и добавлять логи пользователя, сессии, длительности, результата и ошибки без изменения доменной логики.

Рекомендуемый контракт:

```python
from typing import Never, Protocol


class Profiling(Protocol):
    """Поэтапное выполнение профилирования с наблюдаемыми границами."""

    def tables(self) -> tuple[Table, ...]: ...

    def metrics(self) -> tuple[Metric, ...]: ...

    def check(self, metrics: tuple[Metric, ...]) -> None: ...

    def asts(self, metrics: tuple[Metric, ...]) -> tuple[AST, ...]: ...

    def open(self) -> None: ...

    def layouts(self, tables: tuple[Table, ...]) -> tuple[CacheLayout, ...]: ...

    def cache(self, layout: CacheLayout) -> None: ...

    def patch(self, ast: AST, layout: CacheLayout) -> AST: ...

    def execute(self, metric: Metric, ast: AST) -> MetricResponse: ...

    def result(
        self,
        layouts: tuple[CacheLayout, ...],
        responses: tuple[MetricResponse, ...],
    ) -> tuple[MetricResponse, ...]: ...

    def failure(
        self,
        layouts: tuple[CacheLayout, ...],
        responses: tuple[MetricResponse, ...],
        error: Exception,
    ) -> Never: ...
```

Ответственность методов:

- `tables()` и `metrics()` преобразуют входные метаданные в доменные объекты;
- `check()` последовательно вызывает `Metric.is_allowed()` и останавливается на первой ошибке;
- `asts()` создаёт полный список AST только после успешного `check()`;
- `open()` открывает `EngineProtocol`;
- `layouts()` создаёт по одному `CacheLayout` на уникальную таблицу;
- `cache()` выполняет одну партиционную попытку либо до 10 попыток `TABLESAMPLE` только для таблицы без партиций;
- `patch()` применяет `TablePatch` к одному AST метрики;
- `execute(metric, ast)` передаёт один AST в `EngineProtocol` и создаёт `MetricResponse` из метрики и полученного `QueryResultProtocol`;
- `result()` удаляет кеши, закрывает `EngineProtocol` и возвращает накопленные ответы;
- `failure()` удаляет кеши, закрывает `EngineProtocol` и поднимает ошибку с накопленными ответами.

`result()` и `failure()` используют одну внутреннюю процедуру очистки: кеши удаляются в обратном порядке, после чего сессия закрывается даже при ошибке удаления кеша. Эта процедура является деталью реализации `Profiling`, а не новой сущностью.

Каждый метод выполняет только заявленную фазу, имеет явные аргументы и результат и не пишет логи самостоятельно. Контекст пользователя и сессии не входит в `Table`, `Attribute`, `Metric` или AST. Устройство внешнего интерактора и конкретных декораторов в этот документ не входит.

`SequentialProfiling` получает класс ответа при создании: `SequentialProfiling(session, MetricResponse)`. Класс `MetricResponse` передаётся в конструктор, а `execute(metric, ast)` создаёт этот тип из метрики, колонок и строк результата запроса.

`ProfilingError` не является отдельной доменной сущностью. Это ошибка сценария, которая хранит исходную причину и накопленный `tuple[MetricResponse, ...]`.


## Инварианты

- `Profiling` не имеет одного метода полного запуска; `execute(metric, ast)` выполняет один AST для указанной метрики.
- Каждая фаза доступна отдельным публичным методом с явными входом и выходом.
- `Profiling` не пишет логи и не хранит контекст пользователя или вызывающей сессии.
- Недопустимая метрика прекращает дальнейшие проверки и весь запуск до генерации SQL.
- `EngineProtocol` не открывается, пока не созданы все AST метрик.
- `EngineProtocol.execute(ast)` всегда выполняет строку `ast.sql()` и возвращает `QueryResultProtocol`.
- `AST.sql()` всегда сериализует дерево в Spark-диалекте; другой диалект через публичный контракт не передаётся.
- Ни один AST метрики не выполняется, пока не материализованы кеши всех используемых таблиц.
- В рамках одного запуска одна уникальная `Table` соответствует ровно одному `CacheLayout` и одному кешу.
- `CacheLayout` не использует `SELECT *` и не добавляет атрибуты, отсутствующие во входном запросе.
- `PartitionPatch`, `TableSamplePatch` и `TablePatch` возвращают новые AST и не изменяют входные.
- Для каждой `Table` задан `PartitionValue`; `None` не используется.
- При наличии партиций кеш строится только через `WHERE`; `TABLESAMPLE` не применяется.
- `EngineMemoryError` партиционного кеша приводит к ошибке после очистки, а не к `TABLESAMPLE`.
- Для таблицы без партиций значение `PartitionValue` не вычисляется; кеш строится через `TABLESAMPLE`.
- Колонка партиции выбирается ровно одна: приоритет подстрок `day` > `month` > `year` без учёта регистра, затем первое поле; равный приоритет сохраняет входной порядок.
- Вчерашнее значение имеет формат `YYYY-MM-DD` и вычисляется относительно локальной системной даты; явное значение может быть любой непустой строкой.
- При партиционном кеше `MetricResponse.selection` содержит выбранную колонку и фактическое значение.
- При успешном партиционном кеше `TableSamplePercent` и `TableSamplePatch` не создаются.
- Новый `TableSamplePercent` всегда начинается с `1.0`; `decrease()` возвращает новый объект с половинным значением.
- `TableSamplePatch` принимает `TableSamplePercent` и получает `float` только через `percent.value()`.
- AST метрик выполняются строго последовательно и в порядке сформированного списка.
- `PartitionPatch` выполняется не более одного раза для таблицы и не входит в счётчик `TABLESAMPLE`.
- Первая попытка `TABLESAMPLE` для таблицы без партиций всегда использует `1.0`; уменьшение выполняется только после неуспешной попытки из-за нехватки памяти.
- `TABLESAMPLE` ограничен 10 отдельными попытками для таблицы без партиций.
- При успехе возвращается `tuple[MetricResponse, ...]` в порядке выполнения.
- В каждом `MetricResponse` длина каждой строки совпадает с длиной `columns`, а `selection` описывает фактически созданный кеш.
- При ошибке кеши удаляются, `EngineProtocol` закрывается, затем поднимается ошибка с накопленными `MetricResponse`.

## Представление запросов

Все запросы представлены единым объектом `AST`. Его обязательный контракт:

```python
from typing import Protocol


class AST(Protocol):
    """Неизменяемое дерево запроса с сериализацией в Spark SQL."""

    def sql(self) -> str: ...
```

Метод `sql()` создаёт из текущего дерева строку SQL строго в Spark-диалекте. Выбор диалекта и форматирование инкапсулированы внутри `AST` и не передаются вызывающей стороне.

`EngineProtocol.execute(ast)` вызывает `ast.sql()` и выполняет полученную строку. Он возвращает `QueryResultProtocol`, который `SequentialProfiling` передаёт выбранному классу `MetricResponse` вместе с метрикой, колонками и строками. `EngineProtocol` не сериализует дерево и не выбирает SQL-диалект самостоятельно.

`Metric` создаёт исходный AST метрики. `CacheLayout` создаёт исходный AST кеша. Объекты-патчи принимают AST и возвращают новое дерево:

```python
metric = NullCount(attribute)
metric_ast = metric.ast()

layout = CacheLayout(attribute.table)
percent = TableSamplePercent()
cache_ast = TableSamplePatch(layout.ast(), percent).ast()
patched_metric_ast = TablePatch(metric_ast, layout.name()).ast()
```

`PartitionPatch` добавляет фильтрацию по партиции, `TableSamplePatch` добавляет `TABLESAMPLE` со значением `percent.value()`, `TablePatch` заменяет имя единственной таблицы именем кеша. Патчи работают с узлами дерева, а не выполняют поиск и замену текста SQL.

Внешний SQL или DDL, который нужно редактировать и вернуть текстом, также разбирается в AST и сериализуется после изменения.

Текущие классы `Profile` и `TableSample` в `profiling_sql/` относятся к прежней реализации и должны быть мигрированы на `Metric`, `CacheLayout`, `TableSamplePercent`, `PartitionPatch`, `TableSamplePatch` и `TablePatch`. Они не являются частью целевой архитектуры, описанной этим документом.

## Неизменяемые доменные объекты

На верхнем уровне проекта определяется единый декоратор `immutable`. Прямое использование `@dataclass` в классах проекта запрещено:

```python
from dataclasses import dataclass
from typing import dataclass_transform


@dataclass_transform(frozen_default=True)
def immutable(cls):
    """Преобразует класс в неизменяемый объект со слотами."""

    return dataclass(cls, frozen=True, slots=True)
```

Все конкретные доменные классы с состоянием объявляются одновременно через `@final` и `@immutable`:

```python
from typing import final

from immutable import immutable


@final
@immutable
class Table:
    """Таблица с переданными атрибутами и полями партиции."""

    schema: str
    name: str
    attributes: tuple[str, ...]
    partitions: Partitions
```

Порядок декораторов единый: сверху `@final`, под ним `@immutable`. Эти декораторы не применяются к `Protocol`, исключениям и Pydantic-моделям. `dataclass` импортируется только внутри `src/immutable.py`; остальные модули импортируют `immutable` и `final`.

## ADR-PROFILING-001: SQL как исполняемый артефакт

PySpark DataFrame API не используется для описания метрик. `Metric` создаёт AST, который можно логировать и диагностировать до выполнения. `EngineProtocol` исполняет `ast.sql()` и возвращает `QueryResultProtocol`; `SequentialProfiling` создаёт из него `MetricResponse`.

## ADR-PROFILING-002: Метрики вместо профилей

Использовать метрики и оперировать этим понятием. Одна метрика создаёт один AST запроса. Профиль инкапсулирует фильтры и результат, из-за чего результат недетерминирован: некоторые переданные атрибуты неявно не появляются. Проблема многократного обхода таблицы решается предварительным кешированием среза партиции или семпла.

## ADR-001: immutable final classes

Использовать модификатор immutable и final для реализации иммутабельности. Минусы - накладные ресурсы для создания новых обьектов.

## Вопрос на будущее: TablePatch для нескольких таблиц

Текущий `TablePatch(ast, cache_name)` поддерживает только AST с одной таблицей и заменяет её именем кеша. Этого достаточно для атрибутных метрик текущего процесса.

Запросы ссылочной целостности и другие AST с несколькими таблицами требуют отдельного решения. Возможные варианты: передавать в `TablePatch` исходную `Table` вместе с именем кеша либо помечать заменяемые узлы AST идентификаторами таблиц. До принятия решения многотабличный патч не входит в контракт `TablePatch`.


## TODO Later

Оптимизационный слой с кешем, партициями и семплом
