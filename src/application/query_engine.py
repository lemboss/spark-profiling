"""Контракт жизненного цикла и выполнения запросов движком."""

from typing import Protocol, final

from domain.ast import AST


class QueryResultProtocol(Protocol):
    """Предоставляет результат запроса без привязки к драйверу базы данных."""

    def columns(self) -> tuple[str, ...]: ...

    def rows(self) -> tuple[tuple[object, ...], ...]: ...


class EngineError(Exception):
    """Нормализует ошибки открытия, выполнения и закрытия движка."""


@final
class EngineMemoryError(EngineError):
    """Обозначает нехватку памяти при выполнении операции движка."""


class QueryEngine(Protocol):
    """Открывает движок, выполняет AST метрики и закрывает его."""

    def open(self) -> None: ...

    def execute(self, ast: AST) -> QueryResultProtocol: ...

    def close(self) -> None: ...
