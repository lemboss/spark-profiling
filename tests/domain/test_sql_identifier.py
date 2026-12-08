from dataclasses import FrozenInstanceError

import pytest

from domain.sql_identifier import SqlIdentifier


def test_sql_identifier_returns_original_text():
    identifier = SqlIdentifier("orders")

    assert identifier.sql() == "orders", "SQL identifier changed its text"


@pytest.mark.parametrize("text", ["", "9orders", "orders;drop"])
def test_sql_identifier_rejects_invalid_text(text):
    with pytest.raises(ValueError, match="SQL-идентификатор"):
        SqlIdentifier(text)


def test_sql_identifier_is_immutable():
    identifier = SqlIdentifier("orders")

    with pytest.raises(FrozenInstanceError):
        identifier.text = "changed"
