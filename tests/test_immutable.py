from dataclasses import FrozenInstanceError

import pytest

from immutable import immutable


@immutable
class Value:
    content: str


def test_immutable_value_rejects_assignment():
    value = Value("fixed")

    with pytest.raises(FrozenInstanceError):
        value.content = "changed"
