"""Unit tests for mission 1 data and its reference case."""

import re

import pytest

from src.dataset import (
    ATTRIBUTE_GROUPS,
    CITY_POSTAL_CODES,
    CLINICAL_CATALOG,
    MAX_RECORDS,
    MAX_SEED,
    RECORD_COLUMNS,
    SEX_VALUES,
    MedicalRecord,
    generate_records,
    reference_records,
)


@pytest.mark.parametrize("count", [1, 25, MAX_RECORDS])
def test_record_count_and_unique_identifiers(count: int) -> None:
    records = generate_records(count, seed=42)

    assert len(records) == count
    for field in ("record_id", "personal_id"):
        assert len({record[field] for record in records}) == count


def test_attribute_classification_and_record_types() -> None:
    assert ATTRIBUTE_GROUPS == {
        "Técnico": ("record_id",),
        "EID": ("name", "personal_id", "phone", "email"),
        "QID": ("age", "sex", "city", "postal_code"),
        "MI": ("symptoms", "diagnosis", "treatment", "medical_history"),
    }
    expected_types = {field: int if field == "age" else str for field in RECORD_COLUMNS}
    assert MedicalRecord.__annotations__ == expected_types
    for record in generate_records(10, seed=0) + reference_records():
        assert {field: type(value) for field, value in record.items()} == expected_types


def test_seed_reproduces_earlier_records_without_sharing_rng_state() -> None:
    first_batch = generate_records(12, seed=MAX_SEED)
    other_batch = generate_records(12, seed=17)

    assert generate_records(12, seed=MAX_SEED) == first_batch
    assert generate_records(15, seed=MAX_SEED)[:12] == first_batch
    assert [row["name"] for row in first_batch] != [row["name"] for row in other_batch]
    assert {row["record_id"] for row in first_batch}.isdisjoint(
        row["record_id"] for row in other_batch
    )


def test_records_use_fictitious_contacts_and_coherent_catalog_entries() -> None:
    records = generate_records(100, seed=42)
    profiles = {profile["diagnosis"]: profile for profile in CLINICAL_CATALOG}

    assert {row["diagnosis"] for row in records} == profiles.keys()
    for record in records:
        assert record["name"].startswith("Paciente ficticio ")
        assert record["personal_id"].startswith("FICTICIO-")
        assert re.fullmatch(r"000-000-\d{4}", record["phone"])
        assert record["email"].endswith("@securemed.invalid")
        assert 18 <= record["age"] <= 90
        assert record["sex"] in SEX_VALUES
        assert record["postal_code"] in CITY_POSTAL_CODES[record["city"]]
        assert {
            field: record[field] for field in ATTRIBUTE_GROUPS["MI"]
        } == profiles[record["diagnosis"]]


@pytest.mark.parametrize("count", [0, -1, MAX_RECORDS + 1, True, 1.5, "12", None])
def test_invalid_record_count(count: object) -> None:
    with pytest.raises(ValueError, match="número de historiales"):
        generate_records(count, seed=42)


@pytest.mark.parametrize("seed", [-1, MAX_SEED + 1, False, 4.5, "42", None])
def test_invalid_seed(seed: object) -> None:
    with pytest.raises(ValueError, match="semilla"):
        generate_records(1, seed)


def test_reference_records_match_table_three_and_are_independent() -> None:
    reference = reference_records()
    original_fields = ("name", "personal_id", "age", "city", "diagnosis")

    assert [tuple(row[field] for field in original_fields) for row in reference] == [
        ("Ana", "F001", 23, "Sevilla", "Asma"),
        ("Luis", "F002", 27, "Sevilla", "Migraña"),
        ("Clara", "F003", 42, "Jerez", "Asma"),
        ("Pablo", "F004", 46, "Jerez", "Migraña"),
    ]
    assert len({row["record_id"] for row in reference}) == 4
    assert {row["record_id"] for row in reference}.isdisjoint(
        row["record_id"] for row in generate_records(4, seed=42)
    )
    reference[0]["name"] = "Registro modificado"
    assert reference_records()[0]["name"] == "Ana"
