"""Tests for partition construction, anonymity metrics, and authenticated cells."""

import base64
import csv
from collections import Counter, defaultdict
from io import StringIO

import pytest
from cryptography.exceptions import InvalidTag

from src.anonymization import anonymize_records
from src.dataset import generate_records, reference_records
from src.encryption import NONCE_SIZE, decrypt_attribute, generate_recipient_key, unwrap_key
from src.partition import TABLE_COLUMNS, partition_records


@pytest.fixture(scope="module")
def partitioned_reference():
    return partition_records(reference_records(), k=2, t=0)


def test_classification_and_record_links(partitioned_reference) -> None:
    expected_columns = {
        "Tp": ("symptoms", "diagnosis", "treatment", "medical_history"),
        "Ta": ("age", "sex", "city", "postal_code"),
        "Te": ("name", "personal_id", "phone", "email", "age", "sex", "city", "postal_code"),
    }
    assert TABLE_COLUMNS == expected_columns
    records = {row["record_id"]: row for row in reference_records()}
    tables = partitioned_reference.cloud.tables
    assert tables.keys() == expected_columns.keys()
    for name, rows in tables.items():
        assert len(rows) == len(records)
        assert {row["record_id"] for row in rows} == records.keys()
        for row in rows:
            assert row.keys() == {"record_id", *expected_columns[name]}

        payload = partitioned_reference.csv_exports[name].decode("utf-8-sig")
        reader = csv.DictReader(StringIO(payload))
        assert tuple(reader.fieldnames) == expected_columns[name]
        assert list(reader) == [
            {column: row[column] for column in expected_columns[name]} for row in rows
        ]

    for row in tables["Tp"]:
        assert all(row[field] == records[row["record_id"]][field] for field in TABLE_COLUMNS["Tp"])


def test_round_trip_types_and_nonce_uniqueness(partitioned_reference) -> None:
    key = unwrap_key(partitioned_reference.cloud.wrapped_key, partitioned_reference.recipient_key)
    assert len(key) == 16
    assert partitioned_reference.recipient_key.key_size >= 2048
    records = {row["record_id"]: row for row in reference_records()}
    nonces = set()
    for row in reversed(partitioned_reference.cloud.tables["Te"]):
        record_id = row["record_id"]
        for column in TABLE_COLUMNS["Te"]:
            value = row[column]
            nonce = base64.b64decode(value, validate=True)[:NONCE_SIZE]
            assert nonce not in nonces
            nonces.add(nonce)
            original = records[record_id][column]
            assert value != str(original)
            decrypted = decrypt_attribute(key, record_id, column, value)
            assert decrypted == original
            assert type(decrypted) is type(original)
    assert len(nonces) == len(records) * len(TABLE_COLUMNS["Te"])


def test_wrong_keys_tampering_and_cell_swaps_are_rejected(partitioned_reference) -> None:
    cloud = partitioned_reference.cloud
    recipient = partitioned_reference.recipient_key
    with pytest.raises(ValueError):
        unwrap_key(cloud.wrapped_key, generate_recipient_key())

    key = unwrap_key(cloud.wrapped_key, recipient)
    first, second = cloud.tables["Te"][:2]
    record_id = first["record_id"]
    wrong_key = bytes(byte ^ 1 for byte in key)
    with pytest.raises(InvalidTag):
        decrypt_attribute(wrong_key, record_id, "name", first["name"])
    with pytest.raises(InvalidTag):
        decrypt_attribute(key, record_id, "name", second["name"])
    with pytest.raises(InvalidTag):
        decrypt_attribute(key, record_id, "email", first["name"])
    for altered_byte in (NONCE_SIZE, -1):
        payload = bytearray(base64.b64decode(first["name"]))
        payload[altered_byte] ^= 1
        with pytest.raises(InvalidTag):
            decrypt_attribute(key, record_id, "name", base64.b64encode(payload).decode("ascii"))


def test_reference_has_two_balanced_classes_and_expected_gcp(partitioned_reference) -> None:
    result = partitioned_reference.anonymization
    assert result.class_count == 2
    assert result.smallest_class == 2
    assert result.max_distance == 0
    assert result.gcp == pytest.approx((1 + 6 / 23) / 4)
    assert [(row["age"], row["sex"], row["city"], row["postal_code"]) for row in result.rows] == [
        ("[20,29]", "*", "Sevilla", "41001"),
        ("[20,29]", "*", "Sevilla", "41001"),
        ("[40,49]", "*", "Jerez", "11401"),
        ("[40,49]", "*", "Jerez", "11401"),
    ]


def test_t_threshold_changes_generalization_on_skewed_classes() -> None:
    records = reference_records()
    for row in records:
        row["diagnosis"] = "Asma" if row["city"] == "Sevilla" else "Migraña"

    relaxed = anonymize_records(records, k=2, t=0.5)
    strict = anonymize_records(records, k=2, t=0)
    assert relaxed.max_distance == 0.5
    assert strict.max_distance == 0
    assert strict.gcp > relaxed.gcp


def test_postal_prefix_preserves_city_and_region_suppresses_postal_code() -> None:
    first, second = reference_records()[:2]
    second.update(age=first["age"], sex=first["sex"], postal_code="41002")
    prefixed = anonymize_records([first, second], k=2, t=0)
    assert {(row["city"], row["postal_code"]) for row in prefixed.rows} == {
        ("Sevilla", "4100*")
    }
    assert prefixed.gcp == 0.25

    second.update(city="Jerez", postal_code="11401")
    regional = anonymize_records([first, second], k=2, t=0)
    assert {(row["city"], row["postal_code"]) for row in regional.rows} == {
        ("Andalucía", "*")
    }
    assert regional.gcp == 0.5


@pytest.mark.parametrize(("k", "t"), [(1, 1), (3, 0.15), (30, 0)])
def test_privacy_thresholds_and_metrics_recomputed_from_rows(k: int, t: float) -> None:
    records = generate_records(30, seed=73)
    anonymized = anonymize_records(records, k, t)
    diagnoses = {row["record_id"]: row["diagnosis"] for row in records}
    global_counts = Counter(diagnoses.values())
    classes = defaultdict(list)
    for row in anonymized.rows:
        classes[tuple(row[field] for field in TABLE_COLUMNS["Ta"])].append(
            diagnoses[row["record_id"]]
        )
    distances = []
    for values in classes.values():
        counts = Counter(values)
        distances.append(
            sum(
                abs(counts[name] / len(values) - count / len(records))
                for name, count in global_counts.items()
            ) / 2
        )
    assert len(classes) == anonymized.class_count
    assert min(map(len, classes.values())) == anonymized.smallest_class >= k
    assert max(distances) == pytest.approx(anonymized.max_distance)
    assert anonymized.max_distance <= t
    assert 0 <= anonymized.gcp <= 1
    if k == 1 and t == 1:
        assert anonymized.gcp == 0


@pytest.mark.parametrize(
    ("k", "t"), [(0, 0), (5, 0), (True, 0), (2, -0.01), (2, 1.01), (2, float("nan")), (2, True)],
)
def test_invalid_privacy_parameters(k, t) -> None:
    with pytest.raises(ValueError):
        partition_records(reference_records(), k, t)


def test_invalid_dataset() -> None:
    records = reference_records()
    with pytest.raises(ValueError, match="número de historiales"):
        partition_records([], 1, 0.5)
    with pytest.raises(ValueError, match="record_id"):
        partition_records([records[0], records[0]], 1, 0.5)
    records[0]["age"] = "23"
    with pytest.raises(ValueError, match="esquema"):
        partition_records(records, 1, 0.5)


def test_fresh_keys_and_measured_times(partitioned_reference) -> None:
    repeated = partition_records(reference_records(), k=2, t=0)
    first_key = unwrap_key(partitioned_reference.cloud.wrapped_key, partitioned_reference.recipient_key)
    assert unwrap_key(repeated.cloud.wrapped_key, repeated.recipient_key) != first_key
    assert repeated.cloud.tables["Te"] != partitioned_reference.cloud.tables["Te"]
    timings = repeated.timings
    assert timings.full_encryption > 0
    included = timings.keys + timings.selective_encryption + timings.anonymization
    assert timings.total >= included + timings.storage_preparation > 0
    assert timings.encryption_savings_percent == pytest.approx(
        100 * (timings.full_encryption - timings.selective_encryption) / timings.full_encryption
    )
