from dataclasses import FrozenInstanceError

import pytest

from domain.relation import Cardinality, Relation
from domain.sql_identifier import SqlIdentifier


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


def test_relation_preserves_explicit_direction() -> None:
    relation = Relation(
        SqlIdentifier("catalogue"),
        SqlIdentifier("product"),
        SqlIdentifier("category_id"),
        SqlIdentifier("sales"),
        SqlIdentifier("order_line"),
        SqlIdentifier("product_category_id"),
        Cardinality("1:N"),
    )

    assert (
        relation.parent_schema,
        relation.parent_table,
        relation.parent_attr,
        relation.child_schema,
        relation.child_table,
        relation.child_attr,
        relation.cardinality,
    ) == (
        SqlIdentifier("catalogue"),
        SqlIdentifier("product"),
        SqlIdentifier("category_id"),
        SqlIdentifier("sales"),
        SqlIdentifier("order_line"),
        SqlIdentifier("product_category_id"),
        Cardinality("1:N"),
    ), "Relation did not preserve its direction"


def test_relation_builds_directed_join_condition() -> None:
    relation = Relation(
        SqlIdentifier("warehouse"),
        SqlIdentifier("parcel"),
        SqlIdentifier("route_id"),
        SqlIdentifier("transport"),
        SqlIdentifier("route"),
        SqlIdentifier("id"),
        Cardinality("1:1"),
    )

    assert (
        relation.condition(SqlIdentifier("parent_route"), SqlIdentifier("child_parcel"))
        == "parent_route.route_id = child_parcel.id"
    ), "Relation reversed join direction"


def test_relation_allows_attributes_from_same_table() -> None:
    relation = Relation(
        SqlIdentifier("company"),
        SqlIdentifier("employee"),
        SqlIdentifier("id"),
        SqlIdentifier("company"),
        SqlIdentifier("employee"),
        SqlIdentifier("manager_id"),
        Cardinality("1:N"),
    )

    assert (
        relation.condition(SqlIdentifier("manager"), SqlIdentifier("employee"))
        == "manager.id = employee.manager_id"
    ), "Relation rejected a same-table relation"


def test_relation_cannot_be_mutated() -> None:
    relation = Relation(
        SqlIdentifier("core"),
        SqlIdentifier("account"),
        SqlIdentifier("id"),
        SqlIdentifier("ledger"),
        SqlIdentifier("entry"),
        SqlIdentifier("account_id"),
        Cardinality("1:N"),
    )

    with pytest.raises(FrozenInstanceError):
        relation.parent_attr = SqlIdentifier("other_id")
