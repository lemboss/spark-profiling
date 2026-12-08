"""Допустимый неэкранированный SQL-идентификатор."""

import re
from typing import ClassVar, final

from immutable import immutable


@final
@immutable
class SqlIdentifier:
    """Гарантирует корректность неэкранированного SQL-имени."""

    _PATTERN: ClassVar[re.Pattern[str]] = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

    text: str

    def __post_init__(self) -> None:
        if not self._PATTERN.fullmatch(self.text):
            raise ValueError(f"Недопустимый SQL-идентификатор: {self.text!r}")

    def sql(self) -> str:
        return self.text
