"""Reconstruction contracts for the four records from the project report."""

import base64
from dataclasses import replace
from unittest.mock import patch

import pytest

from src.dataset import ATTRIBUTE_GROUPS, RECORD_COLUMNS, reference_records
from src.encryption import NONCE_SIZE, generate_recipient_key
from src.partition import partition_records
from src.reconstruction import ReconstructionError, reconstruct, verify_against_original


CLINICAL = "Investigador clínico"
EPIDEMIOLOGY = "Investigador epidemiológico"
PHYSICIAN = "Médico autorizado"
UNAUTHORIZED = "Destinatario no autorizado"


@pytest.fixture
def partition():
    return partition_records(reference_records(), k=2, t=0)


def test_direct_access_only_reads_medical_information(partition) -> None:
    cloud = replace(partition.cloud, tables={"Tp": partition.cloud.tables["Tp"]})
    tp_only = replace(partition, cloud=cloud)
    original = reference_records()
    with patch("src.reconstruction.unwrap_key") as unwrap, patch(
        "src.reconstruction.decrypt_attribute"
    ) as decrypt:
        result = reconstruct(tp_only, CLINICAL, "Tp")
    unwrap.assert_not_called()
    decrypt.assert_not_called()
    assert result.rows == [
        {field: row[field] for field in ATTRIBUTE_GROUPS["MI"]} for row in original
    ]
    assert result.privacy is None
    assert set(result.timings) == {"table_validation", "direct_access", "total"}
    assert verify_against_original(result, tp_only, original) >= 0


def test_anonymous_merge_matches_mi_and_qids_by_id_and_preserves_privacy(partition) -> None:
    original = reference_records()
    tp = partition.cloud.tables["Tp"]
    ta = partition.cloud.tables["Ta"]
    tp.reverse()
    ta.append(ta.pop(0))
    with patch("src.reconstruction.unwrap_key") as unwrap, patch(
        "src.reconstruction.decrypt_attribute"
    ) as decrypt:
        result = reconstruct(partition, EPIDEMIOLOGY, "Ts")
    unwrap.assert_not_called()
    decrypt.assert_not_called()
    qids = {row["record_id"]: row for row in ta}
    expected = {row["record_id"]: row for row in original}
    assert len(result.rows) == 4
    assert result.record_ids == tuple(row["record_id"] for row in tp)
    for record_id, row in zip(result.record_ids, result.rows):
        assert tuple(row) == ATTRIBUTE_GROUPS["QID"] + ATTRIBUTE_GROUPS["MI"]
        assert {field: row[field] for field in ATTRIBUTE_GROUPS["MI"]} == {
            field: expected[record_id][field] for field in ATTRIBUTE_GROUPS["MI"]
        }
        assert {field: row[field] for field in ATTRIBUTE_GROUPS["QID"]} == {
            field: qids[record_id][field] for field in ATTRIBUTE_GROUPS["QID"]
        }
    assert result.privacy.class_count == 2
    assert result.privacy.smallest_class == 2
    assert result.privacy.max_distance == 0
    assert verify_against_original(result, partition, original) >= 0


def test_original_view_uses_only_tp_and_te_and_restores_schema(partition) -> None:
    cloud = partition.cloud
    del cloud.tables["Ta"]
    cloud.tables["Te"] = list(reversed(cloud.tables["Te"]))
    cloud.tables["Tp"].append(cloud.tables["Tp"].pop(0))
    # Reconstruction has no original-data parameter. The reference is loaded afterward.
    result = reconstruct(partition, PHYSICIAN, "T")
    original = list(reversed(reference_records()))
    assert {row["record_id"]: row for row in result.rows} == {
        row["record_id"]: row for row in original
    }
    assert all(tuple(row) == RECORD_COLUMNS and type(row["age"]) is int for row in result.rows)
    assert verify_against_original(result, partition, original) >= 0
    assert result.timings["full_decryption"] > 0
    assert result.timings["total"] >= result.timings["selective_decryption"]
    assert result.decryption_savings_percent == pytest.approx(
        100 * (1 - result.timings["selective_decryption"] / result.timings["full_decryption"])
    )


@pytest.mark.parametrize(
    ("defect", "message"),
    [
        ("duplicate", "duplicados"),
        ("null", "ausente o inválido"),
        ("missing_id", "ausente o inválido"),
        ("missing_row", "no corresponden"),
        ("unexpected_id", "no corresponden"),
    ],
)
def test_rejects_bad_record_correspondence(partition, defect, message) -> None:
    ta = partition.cloud.tables["Ta"]
    if defect == "duplicate":
        ta[0]["record_id"] = ta[1]["record_id"]
    elif defect == "null":
        ta[0]["record_id"] = None
    elif defect == "missing_id":
        del ta[0]["record_id"]
    elif defect == "missing_row":
        ta.pop()
    else:
        ta[0]["record_id"] = "FOREIGN-ROW"
    with pytest.raises(ReconstructionError, match=message):
        reconstruct(partition, EPIDEMIOLOGY, "Ts")


@pytest.mark.parametrize(
    ("name", "profile", "mode"), [("Tp", CLINICAL, "Tp"), ("Ta", EPIDEMIOLOGY, "Ts"), ("Te", PHYSICIAN, "T")]
)
def test_rejects_tables_from_a_different_run_with_identical_record_ids(
    partition, name, profile, mode
) -> None:
    other = partition_records(reference_records(), k=2, t=0)
    assert other.cloud.record_ids == partition.cloud.record_ids
    partition.cloud.tables[name] = other.cloud.tables[name]
    with pytest.raises(ReconstructionError, match="otra ejecución"):
        reconstruct(partition, profile, mode)


def test_wrong_private_key_stops_before_decryption(partition) -> None:
    with patch("src.reconstruction.decrypt_attribute") as decrypt:
        with pytest.raises(ReconstructionError, match="clave privada RSA"):
            reconstruct(partition, PHYSICIAN, "T", recipient_key=generate_recipient_key())
    decrypt.assert_not_called()


@pytest.mark.parametrize("defect", ["ciphertext", "column_swap", "row_swap"])
def test_rejects_tampered_or_swapped_cells(partition, defect) -> None:
    first, second = partition.cloud.tables["Te"][:2]
    if defect == "ciphertext":
        payload = bytearray(base64.b64decode(first["name"]))
        payload[NONCE_SIZE] ^= 1
        first["name"] = base64.b64encode(payload).decode("ascii")
    elif defect == "column_swap":
        first["name"], first["email"] = first["email"], first["name"]
    else:
        first["name"], second["name"] = second["name"], first["name"]
    with pytest.raises(ReconstructionError, match="autenticar"):
        reconstruct(partition, PHYSICIAN, "T")


@pytest.mark.parametrize(
    ("profile", "mode"),
    [(CLINICAL, "Ts"), (CLINICAL, "T"), (EPIDEMIOLOGY, "Tp"), (EPIDEMIOLOGY, "T"),
     (PHYSICIAN, "Ts"), (UNAUTHORIZED, "T"), (UNAUTHORIZED, "Tp")],
)
def test_access_denial_precedes_table_reads(partition, profile, mode) -> None:
    partition.cloud.tables.clear()
    with pytest.raises(ReconstructionError, match="no está autorizado"):
        reconstruct(partition, profile, mode)


def test_anonymous_view_revalidates_privacy_and_published_values(partition) -> None:
    ta = partition.cloud.tables["Ta"]
    ta[0]["age"] = "23"
    with pytest.raises(ReconstructionError, match="umbrales k y t"):
        reconstruct(partition, EPIDEMIOLOGY, "Ts")

    ta[0]["age"] = ta[1]["age"] = "[20,30]"
    result = reconstruct(partition, EPIDEMIOLOGY, "Ts")
    with pytest.raises(ReconstructionError, match="valores o tipos"):
        verify_against_original(result, partition, reference_records())


def test_anonymous_view_rejects_diagnosis_skew_even_with_classes_of_size_two(partition) -> None:
    ta = partition.cloud.tables["Ta"]
    for column in ATTRIBUTE_GROUPS["QID"]:
        ta[1][column], ta[2][column] = ta[2][column], ta[1][column]
    with pytest.raises(ReconstructionError, match="umbrales k y t"):
        reconstruct(partition, EPIDEMIOLOGY, "Ts")


def test_verification_rejects_medical_information_changes(partition) -> None:
    partition.cloud.tables["Tp"][0]["medical_history"] = "Otro valor"
    result = reconstruct(partition, PHYSICIAN, "T")
    with pytest.raises(ReconstructionError, match="valores o tipos"):
        verify_against_original(result, partition, reference_records())
