"""Tests for trusted references and verification of synthetic records."""

import hashlib
import hmac
import json
from dataclasses import replace
from functools import reduce
from operator import xor

import pytest

from src.dataset import reference_records
from src.local_integrity import (
    METHODS,
    IntegrityScope,
    _xor_digest,
    generate_references,
    prepare_integrity,
    verify_records,
)
from src.partition import partition_records
from src.reconstruction import PROFILE_MODES, reconstruct


@pytest.fixture(scope="module")
def partition():
    return partition_records(reference_records(), k=2, t=0)


def _view(partition, mode):
    profile = next(profile for profile, allowed in PROFILE_MODES.items() if allowed == mode)
    return reconstruct(partition, profile, mode, benchmark_full=False)


@pytest.mark.parametrize("mode", ["Tp", "Ts", "T"])
@pytest.mark.parametrize("method", METHODS)
def test_deterministic_tags_and_intact_reordered_rows(partition, mode, method) -> None:
    result = _view(partition, mode)
    demo = prepare_integrity(result)
    references = demo.references[method]
    reordered = [
        dict(reversed(tuple(row.items()))) for row in reversed(demo.received)
    ]
    regenerated = generate_references(demo.scope, reordered, method, key=demo.participant_key)
    assert regenerated.tags == references.tags
    assert references.size_bytes == len(reordered) * 32
    report = verify_records(demo.scope, reordered, references, key=demo.participant_key)
    assert report.valid
    assert report.passed == len(reordered)
    assert report.detected == 0
    assert report.seconds > 0
    assert references.seconds > 0
    assert demo.participant_key != prepare_integrity(result).participant_key


def test_xor_digest_matches_the_paper_formula_with_right_padding() -> None:
    scope = IntegrityScope("publication", "Tp")
    row = {
        "record_id": "DEMO-1", "symptoms": "Síntoma", "diagnosis": "A",
        "treatment": "Texto más largo", "medical_history": "",
    }
    encoded = [json.dumps(row[column], ensure_ascii=False).encode("utf-8") for column in scope.columns]
    width = max(map(len, encoded))
    combined = bytes(reduce(xor, group) for group in zip(*(part.ljust(width, b"\0") for part in encoded)))
    assert generate_references(scope, [row], "xor").tags["DEMO-1"] == hashlib.sha256(combined).digest()


def test_xor_is_commutative_and_hmac_uses_a_typed_named_representation() -> None:
    assert _xor_digest(["demo", "A", "B"]) == _xor_digest(["demo", "B", "A"])
    scope = IntegrityScope("publication", "Tp")
    row = {
        "record_id": "DEMO-1", "symptoms": "Síntoma", "diagnosis": "A",
        "treatment": "Texto más largo", "medical_history": "",
    }
    key = bytes(range(32))
    payload = [
        "SecureMed local integrity v1", "publication", "Tp",
        [[column, "str", row[column]] for column in scope.columns],
    ]
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    tag = generate_references(scope, [row], "hmac", key=key).tags["DEMO-1"]
    assert tag == hmac.digest(key, encoded, "sha256")


@pytest.mark.parametrize("method", METHODS)
def test_detects_medical_and_identifying_changes_without_touching_originals(partition, method) -> None:
    view = _view(partition, "T")
    demo = prepare_integrity(view)
    assert demo.verify(method).valid
    saved_tag = demo.references[method].tags.copy()
    demo.edit(0, {"diagnosis": "Diagnóstico ficticio de prueba", "age": 31})
    demo.edit(1, {"name": "Paciente ficticio de prueba"})
    assert not demo.reports
    report = demo.verify(method)
    assert [check.status for check in report.checks] == ["mismatch", "mismatch", "ok", "ok"]
    assert report.detected == 2
    assert view.rows == reference_records()
    assert demo.legitimate == view.rows
    assert demo.references[method].tags == saved_tag
    demo.restore()
    assert demo.received == view.rows
    assert demo.verify(method).valid


@pytest.mark.parametrize("method", METHODS)
def test_reports_changed_id_and_missing_original_id(partition, method) -> None:
    demo = prepare_integrity(_view(partition, "T"))
    old_id = demo.legitimate[0]["record_id"]
    demo.edit(0, {"record_id": "DEMO-NUEVO"})
    report = demo.verify(method)
    assert report.checks[0].status == "unexpected_id"
    assert report.missing_records == (old_id,)
    assert report.detected == 1
    assert report.passed == 3
    assert not report.valid


def test_reports_malformed_missing_unexpected_and_duplicate_references(partition) -> None:
    demo = prepare_integrity(_view(partition, "Tp"))
    id1, id2, id3, _ = [row["record_id"] for row in demo.received]
    refs = demo.references["xor"]
    bad_tags = {**refs.tags, id2: b"malformed", "OTHER": bytes(32)}
    del bad_tags[id1]
    duplicate = demo.received[2].copy()
    report = verify_records(demo.scope, [*demo.received, duplicate], replace(refs, tags=bad_tags))
    assert report.missing_references == (id1,)
    assert report.invalid_references == (id2,)
    assert report.unexpected_references == ("OTHER",)
    assert report.checks[0].status == "missing_reference"
    assert report.checks[1].status == "invalid_reference"
    assert sum(check.record_id == id3 and check.status == "duplicate_id" for check in report.checks) == 2
    assert not report.valid


def test_scope_and_hmac_key_must_match(partition) -> None:
    demo = prepare_integrity(_view(partition, "Ts"))
    references = demo.references["hmac"]
    wrong_key = bytes(byte ^ 1 for byte in demo.participant_key)
    report = verify_records(demo.scope, demo.received, references, key=wrong_key)
    assert report.passed == 0
    assert report.detected == len(demo.received)
    assert not report.valid

    for different_scope in (IntegrityScope("other", "Ts"), IntegrityScope(demo.scope.partition_id, "T")):
        with pytest.raises(ValueError, match="otra partición o modalidad"):
            verify_records(different_scope, demo.received, references, key=demo.participant_key)
    with pytest.raises(ValueError, match="requiere la clave"):
        verify_records(demo.scope, demo.received, references)


def test_hmac_binds_publication_but_plain_hash_depends_on_trusted_scope(partition) -> None:
    demo = prepare_integrity(_view(partition, "Tp"))
    other_scope = IntegrityScope("other_publication", "Tp")
    plain_hash = generate_references(other_scope, demo.legitimate, "xor")
    mac = generate_references(other_scope, demo.legitimate, "hmac", key=demo.participant_key)
    assert plain_hash.tags == demo.references["xor"].tags
    assert mac.tags != demo.references["hmac"].tags
