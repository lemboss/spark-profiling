"""Создаёт неизменяемые объекты."""

from dataclasses import dataclass
from typing import dataclass_transform


@dataclass_transform(frozen_default=True)
def immutable(cls):
    """Превращает класс в неизменяемое значение со слотами."""

    return dataclass(cls, frozen=True, slots=True)
