"""Запускаемый пример base_statistics для метаданных country.json.

Требование для запуска:
    pip install sqlglot
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from profiling_sql import BaseStatistics, ColumnMeta, ProfilingMeta, TableMeta, TableSample


def load_country_table(path: Path, *, schema: str = "prx_subscription") -> TableMeta:
    """Загружает country.json, заменяя шаблон схемы на имя для примера."""
    raw = path.read_text(encoding="utf-8")
    payload: dict[str, Any] = json.loads(raw[raw.index("{") :])
    table = payload["tables"][0]
    columns = tuple(
        ColumnMeta(
            name=item["name"],
            data_type=item.get("data_type", ""),
            is_pk=item.get("is_pk", False),
            is_system=item.get("is_system", False),
        )
        for item in table["columns"]
    )
    return TableMeta(schema=schema, table=table["table"], columns=columns)


if __name__ == "__main__":
    meta = ProfilingMeta.from_table(load_country_table(Path(__file__).with_name("country.json")))

    sql_ast_profile = BaseStatistics(meta)
    base_tree = sql_ast_profile.ast()
    sampled_tree = TableSample(sql_ast_profile, percent=1).ast(base_tree)
    print(sampled_tree.sql())
