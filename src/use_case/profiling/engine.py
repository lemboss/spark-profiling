"""Контракт жизненного цикла и выполнения запросов движком."""

from typing import Protocol, final

from domain.ast import AST
from use_case.profiling.query_result import QueryResultProtocol


class EngineError(Exception):
    """Нормализует ошибки открытия, выполнения и закрытия движка."""


@final
class EngineMemoryError(EngineError):
    """Обозначает нехватку памяти при выполнении операции движка."""


class EngineProtocol(Protocol):
    """Открывает движок, выполняет AST метрики и закрывает его."""

    def open(self) -> None: ...

    def execute(self, ast: AST) -> QueryResultProtocol: ...

    def close(self) -> None: ...
