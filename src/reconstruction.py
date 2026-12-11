"""Reconstruct authorized views from the internal vertical partition."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from time import perf_counter
from typing import cast

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey

from src.anonymization import diagnosis_classes, max_diagnosis_distance
from src.dataset import RECORD_COLUMNS, MedicalRecord
from src.encryption import AttributeEncryptor, decrypt_attribute, unwrap_key
from src.partition import (
    ALL_DATA_COLUMNS,
    TABLE_COLUMNS,
    CloudPartition,
    PartitionResult,
    encrypt_table,
)


PROFILE_MODES = {
    "Investigador clínico": "Tp",
    "Investigador epidemiológico": "Ts",
    "Médico autorizado": "T",
    "Destinatario no autorizado": None,
}
MODE_COLUMNS = {
    "Tp": TABLE_COLUMNS["Tp"],
    "Ts": TABLE_COLUMNS["Ta"] + TABLE_COLUMNS["Tp"],
    "T": RECORD_COLUMNS,
}
MODE_SOURCES = {"Tp": ("Tp",), "Ts": ("Tp", "Ta"), "T": ("Tp", "Te")}

Row = dict[str, str | int]


class ReconstructionError(ValueError):
    """A reconstruction request cannot produce a verified view."""


@dataclass(frozen=True)
class PrivacyCheck:
    class_count: int
    smallest_class: int
    max_distance: float
    k: int
    t: float


@dataclass(frozen=True)
class ReconstructionResult:
    partition_id: str
    mode: str
    rows: list[Row]
    record_ids: tuple[str, ...] = field(repr=False)
    timings: dict[str, float]
    privacy: PrivacyCheck | None = None

    @property
    def decryption_savings_percent(self) -> float | None:
        full = self.timings.get("full_decryption")
        if not full:
            return None
        return (1 - self.timings["selective_decryption"] / full) * 100


def required_tables(profile: str, mode: str) -> tuple[str, ...]:
    if mode not in MODE_SOURCES:
        raise ReconstructionError("La modalidad solicitada no existe.")
    if PROFILE_MODES.get(profile) != mode:
        raise ReconstructionError("El perfil seleccionado no está autorizado para esta modalidad.")
    return MODE_SOURCES[mode]


def index_published_table(cloud: CloudPartition, name: str) -> dict[str, dict[str, str]]:
    table = cloud.tables.get(name)
    if table is None:
        raise ReconstructionError(f"Falta la tabla {name} para esta modalidad.")
    indexed = {}
    expected_columns = {"record_id", *TABLE_COLUMNS[name]}
    for row in table:
        if getattr(row, "partition_id", None) != cloud.partition_id:
            raise ReconstructionError(f"La tabla {name} contiene filas de otra ejecución de la partición.")
        record_id = row.get("record_id")
        if not isinstance(record_id, str) or not record_id.strip():
            raise ReconstructionError(f"La tabla {name} contiene un identificador ausente o inválido.")
        if record_id in indexed:
            raise ReconstructionError(f"La tabla {name} contiene identificadores duplicados.")
        if row.keys() != expected_columns or any(type(value) is not str for value in row.values()):
            raise ReconstructionError(f"La tabla {name} no conserva el esquema de la partición.")
        indexed[record_id] = row
    if indexed.keys() != cloud.record_ids or not indexed:
        raise ReconstructionError(f"Los identificadores de {name} no corresponden al lote publicado.")
    return indexed


def _decrypt_table(
    encrypted: dict[str, dict[str, str]], columns: tuple[str, ...], key: bytes
) -> dict[str, Row]:
    try:
        return {
            record_id: {
                column: decrypt_attribute(key, record_id, column, row[column])
                for column in columns
            }
            for record_id, row in encrypted.items()
        }
    except (InvalidTag, ValueError):
        raise ReconstructionError(
            "No se pudo autenticar un atributo cifrado. Puede estar alterado o en otra posición."
        ) from None


def _verify_privacy(rows: list[Row], k: int, t: float) -> PrivacyCheck:
    qid_columns = TABLE_COLUMNS["Ta"]
    # Tp and Ta were already validated as string-valued tables.
    classes = diagnosis_classes(
        (tuple(str(row[column]) for column in qid_columns), str(row["diagnosis"]))
        for row in rows
    )
    sizes = {qid: sum(counts.values()) for qid, counts in classes.items()}
    smallest = min(sizes.values())
    distance = max_diagnosis_distance(classes, sizes, Counter(str(row["diagnosis"]) for row in rows))
    if smallest < k or distance > t:
        raise ReconstructionError("La vista combinada no conserva los umbrales k y t de la partición.")
    return PrivacyCheck(len(classes), smallest, distance, k, t)


def _benchmark_full_decryption(rows: list[MedicalRecord], recipient_key: RSAPrivateKey) -> float:
    encryptor = AttributeEncryptor()
    encrypted = encrypt_table(rows, ALL_DATA_COLUMNS, encryptor)
    key = unwrap_key(encryptor.wrap_key(recipient_key.public_key()), recipient_key)
    indexed = {row["record_id"]: row for row in encrypted}
    started = perf_counter()
    decrypted = _decrypt_table(indexed, ALL_DATA_COLUMNS, key)
    elapsed = perf_counter() - started
    del decrypted
    return elapsed


def reconstruct(
    partition: PartitionResult,
    profile: str,
    mode: str,
    *,
    recipient_key: RSAPrivateKey | None = None,
    benchmark_full: bool = True,
    selected_record: str | None = None,
) -> ReconstructionResult:
    """Execute the authorized mode using only the necessary published tables."""
    started = perf_counter()
    sources = required_tables(profile, mode)
    cloud = partition.cloud
    if not getattr(cloud, "partition_id", None):
        raise ReconstructionError("Vuelve a ejecutar la partición para registrar el origen de las tablas.")
    indexed = {name: index_published_table(cloud, name) for name in sources}
    record_ids = tuple(indexed["Tp"])
    if selected_record is not None:
        if mode != "T" or selected_record not in indexed["Tp"]:
            raise ReconstructionError("El historial no está disponible para esta recuperación.")
        record_ids = (selected_record,)
        indexed["Te"] = {selected_record: indexed["Te"][selected_record]}
    timings = {"table_validation": perf_counter() - started}
    columns = MODE_COLUMNS[mode]
    privacy = None
    operation_started = perf_counter()

    if mode == "Tp":
        rows = [{column: row[column] for column in columns} for row in indexed["Tp"].values()]
        timings["direct_access"] = perf_counter() - operation_started
    elif mode == "Ts":
        rows = [
            {
                **{column: indexed["Ta"][record_id][column] for column in TABLE_COLUMNS["Ta"]},
                **{column: indexed["Tp"][record_id][column] for column in TABLE_COLUMNS["Tp"]},
            }
            for record_id in record_ids
        ]
        timings["anonymous_merge"] = perf_counter() - operation_started
        validation_started = perf_counter()
        thresholds = partition.anonymization
        privacy = _verify_privacy(rows, thresholds.k, thresholds.t)
        timings["privacy_validation"] = perf_counter() - validation_started
    else:
        private_key = recipient_key if recipient_key is not None else partition.recipient_key
        try:
            key = unwrap_key(cloud.wrapped_key, private_key)
        except ValueError:
            raise ReconstructionError(
                "La clave privada RSA no pudo abrir la clave AES de esta partición."
            ) from None
        timings["key_recovery"] = perf_counter() - operation_started

        decrypt_started = perf_counter()
        decrypted = _decrypt_table(indexed["Te"], TABLE_COLUMNS["Te"], key)
        timings["selective_decryption"] = perf_counter() - decrypt_started

        merge_started = perf_counter()
        rows = []
        for record_id in record_ids:
            values = {**decrypted[record_id], **indexed["Tp"][record_id]}
            rows.append({column: values[column] for column in columns})
        timings["original_merge"] = perf_counter() - merge_started
        validation_started = perf_counter()
        expected_types = MedicalRecord.__annotations__
        if any(type(row[column]) is not expected_types[column] for row in rows for column in columns):
            raise ReconstructionError("Los tipos recuperados no coinciden con el esquema original.")
        timings["type_validation"] = perf_counter() - validation_started

    timings["total"] = perf_counter() - started
    if mode == "T" and benchmark_full and selected_record is None:
        timings["full_decryption"] = _benchmark_full_decryption(
            cast(list[MedicalRecord], rows), private_key
        )
    return ReconstructionResult(cloud.partition_id, mode, rows, record_ids, timings, privacy)


def verify_against_original(
    result: ReconstructionResult, partition: PartitionResult, original: Sequence[MedicalRecord]
) -> float:
    """Verify counts, values and exact types without constructing output from the original."""
    started = perf_counter()
    source = {row["record_id"]: row for row in original}
    if (
        result.partition_id != partition.cloud.partition_id
        or len(result.rows) != len(result.record_ids)
        or len(result.rows) != len(original)
        or len(source) != len(original)
        or set(result.record_ids) != source.keys()
    ):
        raise ReconstructionError("El resultado no corresponde al lote original.")

    published_qids = {}
    if result.mode == "Ts":
        published_qids = {row["record_id"]: row for row in partition.anonymization.rows}
        if published_qids.keys() != source.keys():
            raise ReconstructionError("Los QID publicados no corresponden al lote original.")
    columns = MODE_COLUMNS[result.mode]
    for record_id, row in zip(result.record_ids, result.rows):
        expected = source[record_id]
        if result.mode == "Ts":
            expected = {**expected, **published_qids[record_id]}
        if tuple(row) != columns or any(
            type(row[column]) is not type(expected[column]) or row[column] != expected[column]
            for column in columns
        ):
            raise ReconstructionError("Los valores o tipos recuperados difieren de los publicados.")
    return perf_counter() - started
