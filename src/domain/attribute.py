"""Атрибут таблицы и его профильные метаданные."""

from typing import ClassVar, final

from domain.sql_identifier import SqlIdentifier
from domain.table import Table
from immutable import immutable


@final
@immutable
class AttributeMetadata:
    """Тип и признаки атрибута для выбора метрик."""

    _SYSTEM_PREFIXES: ClassVar[tuple[str, ...]] = ("ctl_",)
    _IDENTIFIER_SUFFIXES: ClassVar[tuple[str, ...]] = ("id", "sid", "guid")
    _DATE_SUFFIXES: ClassVar[tuple[str, ...]] = (
        "date",
        "dttm",
        "dt",
        "time",
        "timestamp",
    )
    _INTEGER_TYPES: ClassVar[frozenset[str]] = frozenset(
        ("TINYINT", "SMALLINT", "INT", "INTEGER", "BIGINT")
    )
    _NUMERIC_TYPES: ClassVar[frozenset[str]] = _INTEGER_TYPES | frozenset(
        ("FLOAT", "DOUBLE", "REAL", "DECIMAL", "NUMERIC")
    )
    _STRING_TYPES: ClassVar[frozenset[str]] = frozenset(
        ("STRING", "VARCHAR", "CHAR", "CHARACTER", "TEXT", "CLOB")
    )
    _DISCRETE_TYPES: ClassVar[frozenset[str]] = _STRING_TYPES | _INTEGER_TYPES
    _DECIMAL_TYPES: ClassVar[frozenset[str]] = frozenset(("DECIMAL", "NUMERIC"))

    _name: SqlIdentifier
    _data_type: str
    _is_pk: bool
    _is_system: bool

    def __post_init__(self) -> None:
        if not self._data_type.strip():
            raise ValueError(f"Attribute {self._name.sql()} data_type cannot be empty")
        object.__setattr__(
            self, "_data_type", self._data_type.strip().upper().split("(", 1)[0].strip()
        )

    def sql(self) -> str:
        return self._name.sql()

    def technical(self) -> bool:
        return self._is_system or self._name.sql().casefold().startswith(
            self._SYSTEM_PREFIXES
        )

    def identifier(self) -> bool:
        return self._is_pk or self._name.sql().casefold().endswith(
            self._IDENTIFIER_SUFFIXES
        )

    def numeric(self) -> bool:
        return self._data_type in self._NUMERIC_TYPES

    def decimal(self) -> bool:
        return self._data_type in self._DECIMAL_TYPES

    def discrete(self) -> bool:
        return self._data_type in self._DISCRETE_TYPES

    def dated(self) -> bool:
        return self._name.sql().casefold().endswith(self._DATE_SUFFIXES)


@final
@immutable
class Attribute:
    """Атрибут таблицы с метаданными для доменных метрик."""

    table: Table
    metadata: AttributeMetadata

    def sql(self) -> str:
        return self.metadata.sql()

    def technical(self) -> bool:
        return self.metadata.technical()

    def identifier(self) -> bool:
        return self.metadata.identifier()

    def numeric(self) -> bool:
        return self.metadata.numeric()

    def decimal(self) -> bool:
        return self.metadata.decimal()

    def discrete(self) -> bool:
        return self.metadata.discrete()

    def dated(self) -> bool:
        return self.metadata.dated()
