"""Контракт одной метрики атрибута."""

from typing import Protocol

from domain.ast import AST
from domain.attribute import Attribute


class Metric(Protocol):
    """Проверяет допустимость атрибута и создаёт его SQL AST."""

    attribute: Attribute

    def is_allowed(self) -> bool: ...

    def name(self) -> str: ...

    def ast(self) -> AST: ...
