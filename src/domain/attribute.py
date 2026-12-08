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

    _name: SqlIdentifier
    _data_type: str
    _is_pk: bool
    _is_system: bool

    def __post_init__(self) -> None:
        if not self._data_type.strip():
            raise ValueError(f"Attribute {self._name.sql()} data_type cannot be empty")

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
