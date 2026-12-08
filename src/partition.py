"""Build a vertical partition and time the operations used to publish it."""

import csv
from collections.abc import Sequence
from dataclasses import dataclass, field
from io import StringIO
from time import perf_counter
from uuid import uuid4

from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey

from src.anonymization import AnonymizationResult, anonymize_records
from src.dataset import ATTRIBUTE_GROUPS, RECORD_COLUMNS, MedicalRecord
from src.encryption import AttributeEncryptor, generate_recipient_key


TABLE_COLUMNS = {
    "Tp": ATTRIBUTE_GROUPS["MI"],
    "Ta": ATTRIBUTE_GROUPS["QID"],
    "Te": ATTRIBUTE_GROUPS["EID"] + ATTRIBUTE_GROUPS["QID"],
}
ALL_DATA_COLUMNS = tuple(column for column in RECORD_COLUMNS if column != "record_id")


class PartitionRow(dict[str, str]):
    """Keep provenance with each internal row without adding a data column."""

    def __init__(self, partition_id: str, row: dict[str, str]) -> None:
        super().__init__(row)
        self.partition_id = partition_id


@dataclass(frozen=True)
class CloudPartition:
    tables: dict[str, list[PartitionRow]]
    wrapped_key: bytes
    partition_id: str
    record_ids: frozenset[str]


@dataclass(frozen=True)
class PartitionTimings:
    keys: float
    selective_encryption: float
    full_encryption: float
    anonymization: float
    storage_preparation: float
    total: float

    @property
    def encryption_savings_percent(self) -> float | None:
        if self.full_encryption == 0:
            return None
        return 100 * (1 - self.selective_encryption / self.full_encryption)


@dataclass(frozen=True)
class PartitionResult:
    cloud: CloudPartition
    recipient_key: RSAPrivateKey = field(repr=False)
    anonymization: AnonymizationResult
    csv_exports: dict[str, bytes]
    timings: PartitionTimings


def _validate_records(records: Sequence[MedicalRecord]) -> None:
    expected_types = MedicalRecord.__annotations__
    record_ids = set()
    for row in records:
        if row.keys() != expected_types.keys() or any(
            type(row[column]) is not data_type for column, data_type in expected_types.items()
        ):
            raise ValueError("Los historiales no coinciden con el esquema de la misión 1.")
        record_id = row["record_id"]
        if not record_id or record_id in record_ids:
            raise ValueError("Los record_id deben ser únicos y no pueden estar vacíos.")
        record_ids.add(record_id)


def encrypt_table(
    records: Sequence[MedicalRecord], columns: tuple[str, ...], encryptor: AttributeEncryptor
) -> list[dict[str, str]]:
    return [
        {
            "record_id": row["record_id"],
            **{
                column: encryptor.encrypt(row["record_id"], column, row[column])
                for column in columns
            },
        }
        for row in records
    ]


def _export_csv(rows: list[dict[str, str]], columns: tuple[str, ...]) -> bytes:
    output = StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode("utf-8-sig")


def partition_records(records: Sequence[MedicalRecord], k: int, t: float) -> PartitionResult:
    """Return one complete partition, keeping recipient keys apart from the cloud."""
    started = perf_counter()
    _validate_records(records)

    phase_started = perf_counter()
    anonymized = anonymize_records(records, k, t)
    anonymization_time = perf_counter() - phase_started

    phase_started = perf_counter()
    recipient_key = generate_recipient_key()
    encryptor = AttributeEncryptor()
    wrapped_key = encryptor.wrap_key(recipient_key.public_key())
    keys_time = perf_counter() - phase_started

    phase_started = perf_counter()
    encrypted = encrypt_table(records, TABLE_COLUMNS["Te"], encryptor)
    selective_time = perf_counter() - phase_started

    phase_started = perf_counter()
    tables = {
        "Tp": [
            {
                "record_id": row["record_id"],
                **{column: row[column] for column in TABLE_COLUMNS["Tp"]},
            }
            for row in records
        ],
        "Ta": anonymized.rows,
        "Te": encrypted,
    }
    partition_id = uuid4().hex
    cloud = CloudPartition(
        tables={
            name: [PartitionRow(partition_id, row) for row in rows] for name, rows in tables.items()
        },
        wrapped_key=wrapped_key,
        partition_id=partition_id,
        record_ids=frozenset(row["record_id"] for row in records),
    )
    csv_exports = {
        name: _export_csv(table, TABLE_COLUMNS[name]) for name, table in tables.items()
    }
    finished = perf_counter()

    # Benchmark separately with a fresh key, using the same operation per cell.
    full_encryptor = AttributeEncryptor()
    benchmark_started = perf_counter()
    full_encrypted = encrypt_table(records, ALL_DATA_COLUMNS, full_encryptor)
    full_time = perf_counter() - benchmark_started
    del full_encrypted

    return PartitionResult(
        cloud=cloud,
        recipient_key=recipient_key,
        anonymization=anonymized,
        csv_exports=csv_exports,
        timings=PartitionTimings(
            keys=keys_time,
            selective_encryption=selective_time,
            full_encryption=full_time,
            anonymization=anonymization_time,
            storage_preparation=finished - phase_started,
            total=finished - started,
        ),
    )
