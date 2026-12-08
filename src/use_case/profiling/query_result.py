"""Описывает колонки и строки выполненного запроса."""

from typing import Protocol


class QueryResultProtocol(Protocol):
    """Предоставляет результат запроса без привязки к драйверу базы данных."""

    def columns(self) -> tuple[str, ...]: ...

    def rows(self) -> tuple[tuple[object, ...], ...]: ...
