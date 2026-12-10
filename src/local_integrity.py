"""Verify downloaded synthetic records against trusted local references."""

import json
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from secrets import token_bytes
from time import perf_counter

from cryptography.hazmat.primitives import constant_time, hashes, hmac

from src.reconstruction import MODE_COLUMNS, ReconstructionResult, Row


METHODS = {"xor": "SHA-256 con XOR", "hmac": "HMAC-SHA-256"}
DIGEST_SIZE = 32


@dataclass(frozen=True)
class IntegrityScope:
    partition_id: str
    mode: str

    @property
    def columns(self) -> tuple[str, ...]:
        return ("record_id",) + tuple(field for field in MODE_COLUMNS[self.mode] if field != "record_id")


@dataclass(frozen=True)
class References:
    scope: IntegrityScope
    method: str
    expected_ids: frozenset[str]
    tags: dict[str, bytes]
    seconds: float

    @property
    def size_bytes(self) -> int:
        return len(self.tags) * DIGEST_SIZE


@dataclass(frozen=True)
class RecordCheck:
    record_id: str | None
    status: str
    reference: bytes | None = field(repr=False)
    calculated: bytes | None = field(repr=False)


@dataclass(frozen=True)
class Verification:
    checks: list[RecordCheck]
    missing_records: tuple[str, ...]
    missing_references: tuple[str, ...]
    unexpected_references: tuple[str, ...]
    invalid_references: tuple[str, ...]
    seconds: float

    @property
    def passed(self) -> int:
        return sum(check.status == "ok" for check in self.checks)

    @property
    def detected(self) -> int:
        return sum(
            check.status in {"mismatch", "unexpected_id", "duplicate_id", "invalid_row"}
            for check in self.checks
        )

    @property
    def valid(self) -> bool:
        return self.passed == len(self.checks) and not any((
            self.missing_records, self.missing_references,
            self.unexpected_references, self.invalid_references,
        ))


def _json_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _xor_digest(values: Sequence[str | int]) -> bytes:
    encoded = [_json_bytes(value) for value in values]
    width = max(map(len, encoded))
    combined = 0
    for value in encoded:
        combined ^= int.from_bytes(value.ljust(width, b"\0"), "big")
    digest = hashes.Hash(hashes.SHA256())
    digest.update(combined.to_bytes(width, "big"))
    return digest.finalize()


def _digest(
    row: Row, scope: IntegrityScope, columns: tuple[str, ...], method: str, key: bytes | None
) -> bytes:
    if method == "xor":
        return _xor_digest([row[column] for column in columns])
    fields = [
        (column, "int" if type(row[column]) is int else "str", row[column])
        for column in columns
    ]
    mac = hmac.HMAC(key, hashes.SHA256())
    mac.update(_json_bytes(["SecureMed local integrity v1", scope.partition_id, scope.mode, fields]))
    return mac.finalize()


def _validate_method(method: str, key: bytes | None) -> None:
    if method not in METHODS:
        raise ValueError("El mecanismo de integridad no existe.")
    if method == "hmac" and (type(key) is not bytes or len(key) != DIGEST_SIZE):
        raise ValueError("HMAC requiere la clave de verificación del destinatario.")


def _valid_row(row: Row, types: dict[str, type]) -> bool:
    return row.keys() == types.keys() and all(
        type(row[column]) is expected for column, expected in types.items()
    )


def _record_types(scope: IntegrityScope) -> dict[str, type]:
    return {
        column: int if scope.mode == "T" and column == "age" else str
        for column in scope.columns
    }


def generate_references(
    scope: IntegrityScope, rows: Sequence[Row], method: str, *, key: bytes | None = None
) -> References:
    """Create one reference per legitimate record before simulating modifications."""
    _validate_method(method, key)
    columns = scope.columns
    types = _record_types(scope)
    ids = set()
    for row in rows:
        record_id = row.get("record_id")
        if not _valid_row(row, types) or not record_id or record_id in ids:
            raise ValueError("Los historiales legítimos deben tener un esquema e identificadores válidos.")
        ids.add(record_id)
    if not ids:
        raise ValueError("Se necesita al menos un historial para generar las referencias.")
    started = perf_counter()
    tags = {row["record_id"]: _digest(row, scope, columns, method, key) for row in rows}
    return References(scope, method, frozenset(ids), tags, perf_counter() - started)


def verify_records(
    scope: IntegrityScope,
    rows: Sequence[Row],
    references: References,
    *,
    key: bytes | None = None,
) -> Verification:
    """Verify in received order, matching trusted references by technical identifier."""
    if references.scope != scope:
        raise ValueError("Las referencias pertenecen a otra partición o modalidad de acceso.")
    _validate_method(references.method, key)
    started = perf_counter()
    columns = scope.columns
    types = _record_types(scope)
    identifiers = Counter(row["record_id"] for row in rows if type(row.get("record_id")) is str)
    missing_references = references.expected_ids - references.tags.keys()
    unexpected_references = references.tags.keys() - references.expected_ids
    invalid_references = {
        record_id
        for record_id, tag in references.tags.items()
        if type(tag) is not bytes or len(tag) != DIGEST_SIZE
    }
    results = []
    for row in rows:
        record_id = row.get("record_id")
        if not _valid_row(row, types) or not record_id:
            results.append(RecordCheck(None, "invalid_row", None, None))
            continue
        calculated = _digest(row, scope, columns, references.method, key)
        reference = references.tags.get(record_id)
        if record_id not in references.expected_ids:
            status = "unexpected_id"
            reference = None
        elif identifiers[record_id] > 1:
            status = "duplicate_id"
        elif record_id in missing_references:
            status = "missing_reference"
        elif record_id in invalid_references:
            status = "invalid_reference"
        elif constant_time.bytes_eq(reference, calculated):
            status = "ok"
        else:
            status = "mismatch"
        results.append(RecordCheck(
            record_id, status, reference if isinstance(reference, bytes) else None, calculated
        ))
    return Verification(
        results,
        tuple(sorted(references.expected_ids - identifiers.keys())),
        tuple(sorted(missing_references)),
        tuple(sorted(unexpected_references)),
        tuple(sorted(invalid_references)),
        perf_counter() - started,
    )


@dataclass
class IntegrityDemo:
    scope: IntegrityScope
    legitimate: list[Row]
    received: list[Row]
    references: dict[str, References]
    participant_key: bytes = field(repr=False)
    reports: dict[str, Verification] = field(default_factory=dict)
    revision: int = 0

    def verify(self, method: str) -> Verification:
        report = verify_records(
            self.scope, self.received, self.references[method], key=self.participant_key
        )
        self.reports[method] = report
        return report

    def edit(self, index: int, changes: Row) -> None:
        types = _record_types(self.scope)
        editable = set(MODE_COLUMNS[self.scope.mode])
        if changes.keys() - editable or any(type(value) is not types[name] for name, value in changes.items()):
            raise ValueError("La modificación debe respetar los campos y tipos de la vista.")
        self.received[index].update(changes)
        self.reports.clear()

    def restore(self) -> None:
        self.received = [row.copy() for row in self.legitimate]
        self.reports.clear()
        self.revision += 1


def prepare_integrity(
    result: ReconstructionResult, *, method_order: tuple[str, ...] = tuple(METHODS)
) -> IntegrityDemo:
    """Keep legitimate snapshots, references and the working copy separate."""
    scope = IntegrityScope(result.partition_id, result.mode)
    if len(result.rows) != len(result.record_ids) or any(
        "record_id" in row and row["record_id"] != record_id
        for record_id, row in zip(result.record_ids, result.rows)
    ):
        raise ValueError("La reconstrucción no conserva los identificadores de origen.")
    legitimate = [
        {**row, "record_id": record_id} for record_id, row in zip(result.record_ids, result.rows)
    ]
    key = token_bytes(DIGEST_SIZE)
    references = {
        method: generate_references(scope, legitimate, method, key=key)
        for method in method_order
    }
    return IntegrityDemo(scope, legitimate, [row.copy() for row in legitimate], references, key)
