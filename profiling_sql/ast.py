"""Обёртки над SQLGlot AST."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class SparkAst:
    """SQLGlot AST с инкапсулированными правилами сериализации Spark SQL."""

    tree: Any

    def sql(self) -> str:
        return self.tree.sql(dialect="spark", pretty=True)
