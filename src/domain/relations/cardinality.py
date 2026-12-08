"""Кардинальность направленной связи."""

from typing import final

from immutable import immutable


@final
@immutable
class Cardinality:
    """Хранит и распознаёт кардинальность дочерней стороны связи."""

    _cardinality: str

    def __post_init__(self) -> None:
        if self._cardinality not in ("1:1", "1:N"):
            raise ValueError(f"Недопустимая кардинальность: {self._cardinality!r}")

    def value(self) -> str:
        return self._cardinality

    def many(self) -> bool:
        return self._cardinality == "1:N"
