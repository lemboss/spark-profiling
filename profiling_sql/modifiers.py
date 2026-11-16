"""Модификаторы AST профилей."""

from __future__ import annotations

from .ast import SparkAst
from .profiles import Profile


class TableSample(Profile):
    """Добавляет TABLESAMPLE к AST профилируемой таблицы."""

    def __init__(self, profile: Profile, *, percent: int = 1) -> None:
        if not 0 < percent <= 100:
            raise ValueError("Процент выборки должен быть в диапазоне от 1 до 100")
        self._profile = profile
        self._percent = percent

    def ast(self, tree: SparkAst | None = None) -> SparkAst:
        from sqlglot import exp

        source_tree = tree if tree is not None else self._profile.ast()
        decorated = source_tree.tree.copy()
        sources = [
            source
            for source in decorated.find_all(exp.Table)
            if source.meta_get("profiling_source")
        ]
        if len(sources) != 1:
            raise ValueError("Не найден единственный помеченный источник профилирования")

        source = sources[0]
        if source.args.get("sample") is not None:
            raise ValueError("К источнику уже применён TABLESAMPLE")
        source.set("sample", exp.TableSample(percent=exp.Literal.number(self._percent)))
        return SparkAst(decorated)
