from dataclasses import FrozenInstanceError

import pytest

from domain.attribute import Attribute, AttributeMetadata
from domain.partitions.partition_value import ExplicitPartitionValue
from domain.partitions.partitions import Partitions
from domain.sql_identifier import SqlIdentifier
from domain.table import Table


def attribute(name: str, data_type: str, is_pk: bool, is_system: bool) -> Attribute:
    identifier = SqlIdentifier(name)
    table = Table(
        SqlIdentifier("sales"),
        SqlIdentifier("orders"),
        (identifier,),
        Partitions((), ExplicitPartitionValue("unused")),
    )
    return Attribute(
        table,
        AttributeMetadata(identifier, data_type, is_pk, is_system),
    )


def test_metadata_hides_state():
    metadata = AttributeMetadata(
        SqlIdentifier("amount"),
        "STRING",
        False,
        False,
    )

    assert not any(
        hasattr(metadata, field)
        for field in ("name", "data_type", "is_pk", "is_system")
    ), "attribute metadata exposed its state"


def test_attribute_marks_system_flag_as_technical():
    source = attribute("amount", "STRING", False, True)

    assert source.technical(), "system metadata was not recognized as technical"


def test_attribute_marks_ctl_prefix_as_technical_case_insensitively():
    source = attribute("CTL_batch_id", "STRING", False, False)

    assert source.technical(), "ctl_ prefix was not recognized"


def test_attribute_marks_primary_key_as_identifier():
    source = attribute("code", "STRING", True, False)

    assert source.identifier(), "primary key was not recognized as identifier"


def test_attribute_marks_id_suffix_as_identifier_case_insensitively():
    source = attribute("customer_ID", "STRING", False, False)

    assert source.identifier(), "id suffix was not recognized"


def test_attribute_marks_guid_suffix_as_identifier():
    source = attribute("external_guid", "STRING", False, False)

    assert source.identifier(), "guid suffix was not recognized"


def test_attribute_rejects_empty_data_type():
    with pytest.raises(ValueError, match="data_type"):
        attribute("amount", " ", False, False)


@pytest.mark.parametrize(
    "data_type",
    (
        "tinyint",
        "SMALLINT",
        "INT",
        "INTEGER",
        "BIGINT",
        "FLOAT",
        "DOUBLE",
        "REAL",
        " decimal(12, 2) ",
        "NUMERIC(18, 4)",
    ),
)
def test_attribute_classifies_normalized_numeric_types(data_type: str):
    source = attribute("amount", data_type, False, False)

    assert source.numeric(), "attribute did not classify a normalized numeric type"


@pytest.mark.parametrize("data_type", ("DECIMAL(12, 2)", " numeric(18, 4) "))
def test_attribute_classifies_decimal_types(data_type: str):
    source = attribute("amount", data_type, False, False)

    assert source.decimal(), "attribute did not classify a decimal type"


@pytest.mark.parametrize(
    "data_type",
    (
        "STRING",
        "VARCHAR(40)",
        "CHAR",
        "CHARACTER",
        "TEXT",
        "CLOB",
        "TINYINT",
        "SMALLINT",
        "INT",
        "INTEGER",
        "BIGINT",
    ),
)
def test_attribute_classifies_discrete_types(data_type: str):
    source = attribute("status", data_type, False, False)

    assert source.discrete(), "attribute did not classify a discrete type"


@pytest.mark.parametrize(
    "name",
    ("report_date", "loadedDttm", "event_DT", "startTime", "createdTimestamp"),
)
def test_attribute_classifies_date_names_case_insensitively(name: str):
    source = attribute(name, "STRING", False, False)

    assert source.dated(), "attribute did not classify a date name"


def test_attribute_is_immutable():
    source = attribute("amount", "DECIMAL(12, 2)", False, False)

    with pytest.raises(FrozenInstanceError):
        source.metadata = AttributeMetadata(
            SqlIdentifier("changed"),
            "DECIMAL(12, 2)",
            False,
            False,
        )
