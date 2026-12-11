"""Tests for ranking, protected postings, permissions and reference evaluation."""

import base64
import json
from dataclasses import replace
from math import log, log1p
from unittest.mock import patch

import pytest

from src.dataset import reference_records
from src.encryption import NONCE_SIZE, decrypt_attribute
from src.hybrid_search import (
    ALGORITHMS,
    OWNER,
    PHYSICIAN,
    SearchError,
    authorized_rows,
    build_text_index,
    combine,
    evaluate_search,
    precision_at,
    prepare_search,
    protected_matches,
    query_terms,
    rank_text,
    recover_ranked_record,
    search,
    tokenize,
)
from src.partition import TABLE_COLUMNS, partition_records
from src.reconstruction import PROFILE_MODES


CLINICAL = next(profile for profile, mode in PROFILE_MODES.items() if mode == "Tp")
EPIDEMIOLOGY = next(profile for profile, mode in PROFILE_MODES.items() if mode == "Ts")
UNAUTHORIZED = next(profile for profile, mode in PROFILE_MODES.items() if mode is None)


@pytest.fixture(scope="module")
def prepared():
    rows = reference_records()
    partition = partition_records(rows, k=2, t=0)
    return partition, prepare_search(partition, rows, OWNER)


def test_tokenization_and_deduplication_preserve_compound_identifiers() -> None:
    text = "Ásma, ASMA; cefaléa/migraña; Eva-María. F001 00001 000-000-0001 a@ejemplo.invalid"
    assert tokenize(text) == (
        "asma", "asma", "cefalea", "migrana", "eva", "maria",
        "f001", "00001", "000-000-0001", "a@ejemplo.invalid",
    )
    assert query_terms(text) == (
        "asma", "cefalea", "migrana", "eva", "maria", "f001", "00001",
        "000-000-0001", "a@ejemplo.invalid",
    )
    assert query_terms("FICTICIO-42-00001 · Ficticio-42-00001") == ("ficticio-42-00001",)
    assert not query_terms("!? …")


def test_plain_index_and_exact_scores() -> None:
    index = build_text_index({"a": {"mi": "Asma asma tos"}, "b": {"mi": "tos"}}, ("mi",))
    assert index.postings == {"asma": {"a": 2}, "tos": {"a": 1, "b": 1}}
    assert index.lengths == {"a": 3, "b": 1}
    assert index.average_length == 2
    expected_tfidf = 2 * (1 + log(3 / 2)) + 1
    expected_bm25 = (
        log1p(1) * 2 * 2.5 / (2 + 1.5 * (0.25 + 0.75 * 3 / 2))
        + log1p(0.5 / 2.5) * 2.5 / (1 + 1.5 * (0.25 + 0.75 * 3 / 2))
    )
    for algorithm, expected in (("TF-IDF", expected_tfidf), ("BM25", expected_bm25)):
        ranked = rank_text(index, ("asma", "tos", "asma"), algorithm)
        assert [row[0] for row in ranked] == ["a", "b"]
        assert ranked[0][1] == pytest.approx(expected)


def test_protected_index_contains_only_tokens_and_sealed_postings(prepared) -> None:
    _, assets = prepared
    provider = assets.provider
    clear = json.loads(provider.medical.to_bytes())
    assert "asma" in clear["postings"] and "sevilla" not in clear["postings"]
    assert set(provider.medical_rows["REF-001"]) == set(TABLE_COLUMNS["Tp"])
    assert set(provider.anonymous_rows["REF-001"]) == set(TABLE_COLUMNS["Ta"])
    protected = json.loads(provider.protected_bytes())
    assert len(protected) == len(provider.protected)
    assert all(len(bytes.fromhex(token)) == 32 for token in protected)
    nonces = {base64.b64decode(value)[:NONCE_SIZE] for value in protected.values()}
    assert len(nonces) == len(protected)
    assert b'"sevilla"' not in provider.protected_bytes().lower()
    assert b"REF-001" not in provider.protected_bytes()
    assert "f001" in assets.owner_reference.postings
    metrics = assets.preparation
    assert metrics.medical_size == len(provider.medical.to_bytes())
    assert metrics.protected_size == len(provider.protected_bytes())
    assert metrics.reference_size == len(assets.owner_reference.to_bytes())
    assert metrics.medical_seconds > 0 and metrics.protected_seconds > 0


def test_protected_lookup_wrong_keys_and_authentication(prepared) -> None:
    _, assets = prepared
    provider, keys = assets.provider, assets.recipient_keys
    terms = query_terms("F001, 41001, SÉVILLA")
    assert protected_matches(provider, PHYSICIAN, terms, keys) == {
        "f001": ("REF-001",), "41001": ("REF-001", "REF-002"),
        "sevilla": ("REF-001", "REF-002"),
    }
    wrong_token = replace(keys, token=bytes(byte ^ 1 for byte in keys.token))
    assert all(not hits for hits in protected_matches(provider, PHYSICIAN, terms, wrong_token).values())
    wrong_cipher = replace(keys, postings=bytes(byte ^ 1 for byte in keys.postings))
    with pytest.raises(SearchError, match="autenticar"):
        protected_matches(provider, PHYSICIAN, terms, wrong_cipher)
    with pytest.raises(SearchError, match="no está autorizado"):
        protected_matches(provider, CLINICAL, terms, keys)


def test_combine_exact_multipliers_and_ties_and_protected_only() -> None:
    clear = [("a", 9.0), ("b", 6.0), ("c", 4.0), ("d", 3.0)]
    matches = {"one": ("b", "c", "d", "x", "d"), "two": ("c", "d"), "three": ("d",)}
    hits = combine(clear, matches)
    assert [(hit.record_id, hit.protected_count, hit.final_score) for hit in hits] == [
        ("a", 0, 9.0), ("d", 3, 9.0), ("c", 2, 8.0), ("b", 1, 6.0),
    ]


@pytest.mark.parametrize("algorithm", ALGORITHMS)
def test_two_hits_rerank_and_online_search_needs_neither_originals_nor_te(algorithm) -> None:
    originals = reference_records()
    partition = partition_records(originals, k=2, t=0)
    assets = prepare_search(partition, originals, OWNER)
    provider, keys = assets.provider, assets.recipient_keys
    originals.clear()
    partition.cloud.tables.pop("Te")
    del assets, partition
    result = search(provider, PHYSICIAN, "Asma Clara Jerez Clara", algorithm, keys=keys)
    assert [hit.record_id for hit in result.ranked] == ["REF-003", "REF-001"]
    first = result.ranked[0]
    assert first.original_rank == 2
    assert first.protected_count == 2 and first.final_score == first.original_score * 2
    assert set(result.timings) == {"protected", "clear", "merge", "total"}
    assert not search(provider, PHYSICIAN, "F004", algorithm, keys=keys).ranked


def test_permissions_projections_and_selective_recovery(prepared) -> None:
    partition, assets = prepared
    provider = assets.provider
    with pytest.raises(SearchError, match="no está autorizado"):
        search(provider, UNAUTHORIZED, "asma", "TF-IDF")
    with pytest.raises(SearchError, match="propietario"):
        prepare_search(partition, reference_records(), CLINICAL)
    with pytest.raises(SearchError, match="propietario"):
        evaluate_search(assets, reference_records(), CLINICAL)
    with pytest.raises(SearchError, match="claves"):
        search(provider, PHYSICIAN, "asma", "TF-IDF")
    solo_original = search(provider, CLINICAL, "F001", "TF-IDF", keys=assets.recipient_keys)
    assert not solo_original.ranked and not solo_original.matches

    clinical = search(provider, CLINICAL, "asma", "TF-IDF")
    epi = search(provider, EPIDEMIOLOGY, "asma", "TF-IDF")
    assert not clinical.matches and not epi.matches
    mi = authorized_rows(provider, CLINICAL, clinical, 1)[0]
    qid_mi = authorized_rows(provider, EPIDEMIOLOGY, epi, 1)[0]
    assert not set(TABLE_COLUMNS["Te"]) & mi.keys()
    assert set(TABLE_COLUMNS["Ta"]) <= qid_mi.keys() and "record_id" not in qid_mi
    assert not {"name", "personal_id", "phone", "email"} & qid_mi.keys()
    with pytest.raises(SearchError, match="no pertenece"):
        authorized_rows(provider, CLINICAL, epi, 1)
    with pytest.raises(SearchError, match="autoriza"):
        recover_ranked_record(provider, partition, CLINICAL, clinical, 1)

    hybrid = search(provider, PHYSICIAN, "Asma Clara Jerez", "BM25", keys=assets.recipient_keys)
    with patch("src.reconstruction.decrypt_attribute", wraps=decrypt_attribute) as decrypt:
        recovered = recover_ranked_record(provider, partition, PHYSICIAN, hybrid, 1)
    assert recovered == reference_records()[2]
    assert decrypt.call_count == len(TABLE_COLUMNS["Te"])


def test_empty_no_hits_repeated_query_and_precision(prepared) -> None:
    _, assets = prepared
    provider = assets.provider
    with pytest.raises(SearchError, match="palabra"):
        search(provider, CLINICAL, " ... ", "BM25")
    with pytest.raises(SearchError, match="algoritmo"):
        search(provider, CLINICAL, "asma", "unknown")
    assert not search(provider, CLINICAL, "palabrainexistente", "TF-IDF").ranked
    first = search(provider, CLINICAL, "asma", "BM25")
    assert search(provider, CLINICAL, "asma, ÁSMA", "BM25").ranked == first.ranked
    assert precision_at(["a", "b", "c"], {"a", "c"}, 5) == 0.4
    assert precision_at(["a", "b", "c"], {"a", "c"}, 10) == 0.2
    assert precision_at([], {"a"}, 5) == 0


def test_owner_evaluation_uses_objective_labels_and_new_indexes_reject_old_result(prepared) -> None:
    partition, assets = prepared
    evaluation = evaluate_search(assets, reference_records(), OWNER)
    assert len(evaluation) == 12
    assert {row.mode for row in evaluation} == {"TF-IDF", "BM25", "HS-T", "HS-B"}
    asma = [row for row in evaluation if row.query == "Asma"]
    assert all(row.relevant_count == 2 and row.p5 == 0.4 and row.p10 == 0.2 for row in asma)
    mixed = [row for row in evaluation if row.query.startswith("Migraña")]
    assert all(row.relevant_count == 1 for row in mixed)
    newer = prepare_search(partition, reference_records(), OWNER)
    assert newer.provider.protected.keys() != assets.provider.protected.keys()
    result = search(assets.provider, CLINICAL, "asma", "TF-IDF")
    with pytest.raises(SearchError, match="índices activos"):
        authorized_rows(newer.provider, CLINICAL, result, 1)
