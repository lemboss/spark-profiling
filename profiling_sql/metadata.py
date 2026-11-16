"""Метаданные таблиц и единая классификация колонок."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import re


INTEGER_TYPES = {"TINYINT", "SMALLINT", "INT", "INTEGER", "BIGINT"}
NUMERIC_TYPES = INTEGER_TYPES | {"FLOAT", "DOUBLE", "REAL", "DECIMAL", "NUMERIC"}
STRING_TYPES = {"STRING", "VARCHAR", "CHAR", "CHARACTER", "TEXT", "CLOB"}
DATE_PREFIXES = ("DATE", "TIMESTAMP")
DATE_NAME_SUFFIXES = ("date", "dttm", "dt", "time", "timestamp")
IDENTIFIER_SUFFIXES = ("id", "sid", "guid")
IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


@dataclass(frozen=True)
class ColumnMeta:
    name: str
    data_type: str
    is_pk: bool = False
    is_system: bool = False


@dataclass(frozen=True)
class TableMeta:
    schema: str
    table: str
    columns: tuple[ColumnMeta, ...]

    @property
    def sql_name(self) -> str:
        # В примере идентификаторы не экранируются, как зафиксировано в спеках.
        for value in (self.schema, self.table, *(column.name for column in self.columns)):
            if not IDENTIFIER.fullmatch(value):
                raise ValueError(f"Недопустимый неэкранированный идентификатор: {value!r}")
        return f"{self.schema}.{self.table}"


class ColumnKind(str, Enum):
    SYSTEM = "system"
    IDENTIFIER = "identifier"
    NUMERIC = "numeric"
    DATE_TIME = "date_time"
    STRING_DATE = "string_date"
    STRING = "string"
    OTHER = "other"


@dataclass(frozen=True)
class ClassifiedColumn:
    """Колонка после единой нормализации и классификации."""

    source: ColumnMeta
    data_type: str
    kind: ColumnKind

    @property
    def name(self) -> str:
        return self.source.name

    @property
    def alias(self) -> str:
        return self.name.upper()


class ColumnClassifier:
    """Единственное место с правилами классификации колонок."""

    @staticmethod
    def classify(column: ColumnMeta) -> ClassifiedColumn:
        data_type = ColumnClassifier.normalize_type(column)
        name = column.name.casefold()

        if column.is_system or name.startswith("ctl_"):
            kind = ColumnKind.SYSTEM
        elif column.is_pk or name.endswith(IDENTIFIER_SUFFIXES):
            kind = ColumnKind.IDENTIFIER
        elif data_type in NUMERIC_TYPES:
            kind = ColumnKind.NUMERIC
        elif data_type.startswith(DATE_PREFIXES):
            kind = ColumnKind.DATE_TIME
        elif data_type in STRING_TYPES and name.endswith(DATE_NAME_SUFFIXES):
            kind = ColumnKind.STRING_DATE
        elif data_type in STRING_TYPES:
            kind = ColumnKind.STRING
        else:
            kind = ColumnKind.OTHER

        return ClassifiedColumn(source=column, data_type=data_type, kind=kind)

    @staticmethod
    def normalize_type(column: ColumnMeta) -> str:
        if not isinstance(column.data_type, str) or not column.data_type.strip():
            raise ValueError(f"У колонки {column.name!r} отсутствует data_type")
        return column.data_type.strip().upper().split("(", 1)[0].strip()


@dataclass(frozen=True)
class ProfilingMeta:
    """Единый вход для всех профилей: таблица и классифицированные колонки."""

    table: TableMeta
    columns: tuple[ClassifiedColumn, ...]

    @classmethod
    def from_table(cls, table: TableMeta) -> "ProfilingMeta":
        return cls(
            table=table,
            columns=tuple(ColumnClassifier.classify(column) for column in table.columns),
        )
