from dataclasses import FrozenInstanceError

import pytest

from domain.relations.cardinality import Cardinality


@pytest.mark.parametrize("value", ("1:1", "1:N"))
def test_cardinality_returns_supported_value(value: str) -> None:
    cardinality = Cardinality(value)

    assert cardinality.value() == value, "Cardinality did not preserve its value"


@pytest.mark.parametrize(("value", "expected"), (("1:1", False), ("1:N", True)))
def test_cardinality_recognizes_many_child_side(value: str, expected: bool) -> None:
    cardinality = Cardinality(value)

    assert (
        cardinality.many() is expected
    ), "Cardinality identified child side incorrectly"


def test_cardinality_rejects_unknown_value() -> None:
    with pytest.raises(ValueError, match="Недопустимая кардинальность"):
        Cardinality("1:M")


def test_cardinality_cannot_be_mutated() -> None:
    cardinality = Cardinality("1:N")

    with pytest.raises(FrozenInstanceError):
        cardinality._cardinality = "1:1"
