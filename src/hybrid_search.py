"""Clear and protected indexes, authorized retrieval and ranking evaluation."""

import base64
import json
import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from hmac import digest
from math import log, log1p
from secrets import token_bytes
from time import perf_counter
from uuid import uuid4

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from src.dataset import MedicalRecord
from src.encryption import NONCE_SIZE
from src.partition import ALL_DATA_COLUMNS, TABLE_COLUMNS, PartitionResult
from src.reconstruction import PROFILE_MODES, Row, index_published_table, reconstruct


OWNER = "Propietario · Evaluación"
PHYSICIAN = next(profile for profile, mode in PROFILE_MODES.items() if mode == "T")
ALGORITHMS = ("TF-IDF", "BM25")
INDEX_VERSION = 1
BM25_K1 = 1.5
BM25_B = 0.75
MI = TABLE_COLUMNS["Tp"]
QID = TABLE_COLUMNS["Ta"]
PROTECTED = TABLE_COLUMNS["Te"]
_TOKENS = re.compile(r"[a-z0-9]+(?:[.@_+\-][a-z0-9]+)*")
_WORDS = re.compile(r"[a-z0-9]+")


class SearchError(ValueError):
    """A search request cannot be executed or disclosed under its current scope."""


def tokenize(text: str) -> tuple[str, ...]:
    plain = "".join(
        char for char in unicodedata.normalize("NFKD", text.casefold())
        if not unicodedata.combining(char)
    )
    tokens = []
    for candidate in _TOKENS.findall(plain):
        if "@" in candidate or any(char.isdigit() for char in candidate):
            tokens.append(candidate)
        else:
            tokens.extend(_WORDS.findall(candidate))
    return tuple(tokens)


def query_terms(query: str) -> tuple[str, ...]:
    return tuple(dict.fromkeys(tokenize(query)))


def _encode(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


@dataclass(frozen=True)
class TextIndex:
    postings: dict[str, dict[str, int]]
    lengths: dict[str, int]
    average_length: float

    def to_bytes(self) -> bytes:
        return _encode({
            "postings": self.postings, "lengths": self.lengths, "average_length": self.average_length,
        })


def build_text_index(
    rows: Mapping[str, Mapping[str, str | int]], columns: tuple[str, ...]
) -> TextIndex:
    postings = defaultdict(dict)
    lengths = {}
    for record_id, row in rows.items():
        frequencies = Counter(tokenize(" ".join(str(row[column]) for column in columns)))
        lengths[record_id] = sum(frequencies.values())
        for term, frequency in frequencies.items():
            postings[term][record_id] = frequency
    average = sum(lengths.values()) / len(lengths) if lengths else 0.0
    return TextIndex(dict(postings), lengths, average)


def rank_text(index: TextIndex, terms: Sequence[str], algorithm: str) -> list[tuple[str, float]]:
    if algorithm not in ALGORITHMS:
        raise SearchError("El algoritmo de relevancia no existe.")
    scores = defaultdict(float)
    total = len(index.lengths)
    for term in dict.fromkeys(terms):
        postings = index.postings.get(term)
        if not postings:
            continue
        if algorithm == "TF-IDF":
            idf = 1 + log((total + 1) / (len(postings) + 1))
            for record_id, frequency in postings.items():
                scores[record_id] += frequency * idf
        else:
            idf = log1p((total - len(postings) + 0.5) / (len(postings) + 0.5))
            for record_id, frequency in postings.items():
                length_weight = 1 - BM25_B + BM25_B * index.lengths[record_id] / index.average_length
                scores[record_id] += idf * frequency * (BM25_K1 + 1) / (frequency + BM25_K1 * length_weight)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))


@dataclass(frozen=True)
class SearchKeys:
    token: bytes = field(repr=False)
    postings: bytes = field(repr=False)


@dataclass(frozen=True)
class ProviderIndex:
    partition_id: str
    index_id: str
    medical: TextIndex
    protected: dict[bytes, bytes] = field(repr=False)
    medical_rows: dict[str, dict[str, str]] = field(repr=False)
    anonymous_rows: dict[str, dict[str, str]] = field(repr=False)

    def protected_bytes(self) -> bytes:
        return _encode({
            token.hex(): base64.b64encode(encoded).decode("ascii")
            for token, encoded in self.protected.items()
        })


@dataclass(frozen=True)
class Preparation:
    medical_seconds: float
    protected_seconds: float
    reference_seconds: float
    medical_size: int
    protected_size: int
    reference_size: int


@dataclass(frozen=True)
class EvaluationQuery:
    text: str
    criteria: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class SearchAssets:
    provider: ProviderIndex
    recipient_keys: SearchKeys = field(repr=False)
    owner_reference: TextIndex = field(repr=False)
    examples: tuple[str, ...]
    evaluation_queries: tuple[EvaluationQuery, ...] = field(repr=False)
    preparation: Preparation
    version: int = INDEX_VERSION


def _token(key: bytes, term: str) -> bytes:
    return digest(key, term.encode("utf-8"), "sha256")


def _aad(index_id: str, token: bytes) -> bytes:
    return index_id.encode("ascii") + b"\0" + token


def _build_protected(
    rows: Mapping[str, MedicalRecord], keys: SearchKeys, index_id: str
) -> dict[bytes, bytes]:
    matches = defaultdict(list)
    for record_id, row in rows.items():
        terms = set(tokenize(" ".join(str(row[column]) for column in PROTECTED)))
        for term in terms:
            matches[term].append(record_id)
    by_token = sorted((_token(keys.token, term), ids) for term, ids in matches.items())
    cipher = AESGCM(keys.postings)
    encrypted = {}
    for counter, (token, ids) in enumerate(by_token):
        nonce = counter.to_bytes(NONCE_SIZE, "big")
        encrypted[token] = nonce + cipher.encrypt(nonce, _encode(sorted(ids)), _aad(index_id, token))
    return encrypted


def _evaluation_queries(originals: Sequence[MedicalRecord]) -> tuple[EvaluationQuery, ...]:
    first = next((row for row in originals if row["diagnosis"] == "Asma"), originals[0])
    second = next((row for row in originals if row["diagnosis"] == "Migraña"), originals[0])
    result = []
    for row, fields in (
        (first, ("diagnosis",)),
        (second, ("diagnosis", "city")),
        (first, ("diagnosis", "city", "sex")),
    ):
        criteria = tuple((name, row[name]) for name in fields)
        result.append(EvaluationQuery(" ".join(value for _, value in criteria), criteria))
    return tuple(result)


def prepare_search(
    partition: PartitionResult, originals: Sequence[MedicalRecord], profile: str
) -> SearchAssets:
    if profile != OWNER:
        raise SearchError("La preparación de índices corresponde al propietario.")
    cloud = partition.cloud
    medical_rows = {
        record_id: {column: row[column] for column in MI}
        for record_id, row in index_published_table(cloud, "Tp").items()
    }
    anonymous_rows = {
        record_id: {column: row[column] for column in QID}
        for record_id, row in index_published_table(cloud, "Ta").items()
    }
    originals_by_id = {row["record_id"]: row for row in originals}
    if (
        len(originals) != len(originals_by_id)
        or originals_by_id.keys() != cloud.record_ids
        or any(
            original[column] != medical_rows[record_id][column]
            for record_id, original in originals_by_id.items() for column in MI
        )
    ):
        raise SearchError("Los historiales legítimos no corresponden a la partición seleccionada.")

    started = perf_counter()
    medical = build_text_index(medical_rows, MI)
    medical_time = perf_counter() - started

    index_id = uuid4().hex
    keys = SearchKeys(token_bytes(32), AESGCM.generate_key(bit_length=128))
    started = perf_counter()
    protected = _build_protected(originals_by_id, keys, index_id)
    protected_time = perf_counter() - started

    started = perf_counter()
    reference = build_text_index(originals_by_id, ALL_DATA_COLUMNS)
    reference_time = perf_counter() - started

    provider = ProviderIndex(cloud.partition_id, index_id, medical, protected, medical_rows, anonymous_rows)
    examples = tuple(dict.fromkeys(row["diagnosis"] for row in medical_rows.values()))[:3]
    return SearchAssets(
        provider, keys, reference, examples, _evaluation_queries(originals),
        Preparation(
            medical_time, protected_time, reference_time, len(medical.to_bytes()),
            len(provider.protected_bytes()), len(reference.to_bytes()),
        ),
    )


def protected_matches(
    provider: ProviderIndex, profile: str, terms: Sequence[str], keys: SearchKeys
) -> dict[str, tuple[str, ...]]:
    if profile != PHYSICIAN:
        raise SearchError("El perfil no está autorizado para consultar el índice protegido.")
    cipher = AESGCM(keys.postings)
    matches = {}
    for term in dict.fromkeys(terms):
        token = _token(keys.token, term)
        encoded = provider.protected.get(token)
        if encoded is None:
            matches[term] = ()
            continue
        try:
            decoded = cipher.decrypt(encoded[:NONCE_SIZE], encoded[NONCE_SIZE:], _aad(provider.index_id, token))
        except (InvalidTag, ValueError):
            raise SearchError("No se pudo autenticar la lista de coincidencias.") from None
        matches[term] = tuple(json.loads(decoded))
    return matches


@dataclass(frozen=True)
class RankedHit:
    record_id: str = field(repr=False)
    original_rank: int
    original_score: float
    protected_count: int
    final_score: float


def combine(
    clear: Sequence[tuple[str, float]], matches: Mapping[str, Sequence[str]]
) -> list[RankedHit]:
    counts = Counter(record_id for ids in matches.values() for record_id in set(ids))
    hits = [
        RankedHit(record_id, rank, score, counts[record_id], score * max(1, counts[record_id]))
        for rank, (record_id, score) in enumerate(clear, start=1)
    ]
    return sorted(hits, key=lambda hit: (-hit.final_score, hit.record_id))


@dataclass(frozen=True)
class SearchResult:
    index_id: str
    profile: str
    algorithm: str
    ranked: list[RankedHit]
    matches: dict[str, tuple[str, ...]] = field(repr=False)
    timings: dict[str, float]


def search(
    provider: ProviderIndex, profile: str, query: str, algorithm: str,
    *, keys: SearchKeys | None = None,
) -> SearchResult:
    mode = PROFILE_MODES.get(profile)
    if mode is None:
        raise SearchError("El perfil seleccionado no está autorizado para buscar.")
    if mode == "T" and keys is None:
        raise SearchError("El médico necesita las claves de la búsqueda protegida.")

    started = perf_counter()
    terms = query_terms(query)
    if not terms:
        raise SearchError("Introduce al menos una palabra clave.")
    timings = {}
    matches = {}
    if mode == "T":
        phase = perf_counter()
        matches = protected_matches(provider, profile, terms, keys)
        timings["protected"] = perf_counter() - phase
    phase = perf_counter()
    clear = rank_text(provider.medical, terms, algorithm)
    timings["clear"] = perf_counter() - phase
    phase = perf_counter()
    ranked = combine(clear, matches)
    if mode == "T":
        timings["merge"] = perf_counter() - phase
    timings["total"] = perf_counter() - started
    return SearchResult(provider.index_id, profile, algorithm, ranked, matches, timings)


def _require_result(provider: ProviderIndex, profile: str, result: SearchResult) -> str:
    mode = PROFILE_MODES.get(profile)
    if mode is None or result.profile != profile or result.index_id != provider.index_id:
        raise SearchError("El resultado no pertenece al perfil o a los índices activos.")
    return mode


def authorized_rows(
    provider: ProviderIndex, profile: str, result: SearchResult, limit: int
) -> list[dict[str, str | int | float]]:
    mode = _require_result(provider, profile, result)
    if type(limit) is not int or limit < 1:
        raise SearchError("El límite de resultados debe ser un entero positivo.")
    rows = []
    for rank, hit in enumerate(result.ranked[:limit], 1):
        row: dict[str, str | int | float] = {
            "Posición": rank, "Posición inicial": hit.original_rank,
            "Puntuación original": hit.original_score, "Puntuación final": hit.final_score,
        }
        if mode == "T":
            row["Coincidencias protegidas"] = hit.protected_count
        if mode == "Ts":
            row.update(provider.anonymous_rows[hit.record_id])
        row.update(provider.medical_rows[hit.record_id])
        rows.append(row)
    return rows


def recover_ranked_record(
    provider: ProviderIndex, partition: PartitionResult, profile: str,
    result: SearchResult, rank: int,
) -> Row:
    mode = _require_result(provider, profile, result)
    if mode != "T" or provider.partition_id != partition.cloud.partition_id:
        raise SearchError("El perfil o la publicación no autoriza la recuperación completa.")
    if type(rank) is not int or not 1 <= rank <= len(result.ranked):
        raise SearchError("La posición seleccionada no corresponde a ningún resultado.")
    record_id = result.ranked[rank - 1].record_id
    return reconstruct(partition, profile, "T", selected_record=record_id).rows[0]


def precision_at(ranked: Sequence[str], relevant: set[str], cutoff: int) -> float:
    if type(cutoff) is not int or cutoff < 1:
        raise SearchError("El umbral de precisión debe ser un entero positivo.")
    return sum(record_id in relevant for record_id in ranked[:cutoff]) / cutoff


@dataclass(frozen=True)
class EvaluationResult:
    query: str
    mode: str
    result_count: int
    relevant_count: int
    p5: float
    p10: float
    timings: dict[str, float]
    protected_count: int = 0


def evaluate_search(
    assets: SearchAssets, originals: Sequence[MedicalRecord], profile: str, *, hybrid_first: bool = False
) -> list[EvaluationResult]:
    if profile != OWNER:
        raise SearchError("La evaluación con datos originales es exclusiva del propietario.")
    if len(originals) != len(assets.provider.medical_rows) or {
        row["record_id"] for row in originals
    } != assets.provider.medical_rows.keys():
        raise SearchError("El lote de referencia no corresponde a los índices activos.")
    results = []
    for case in assets.evaluation_queries:
        relevant = {
            row["record_id"] for row in originals
            if all(row[column] == value for column, value in case.criteria)
        }
        for algorithm, hybrid_name in zip(ALGORITHMS, ("HS-T", "HS-B")):
            if hybrid_first:
                hybrid = search(assets.provider, PHYSICIAN, case.text, algorithm, keys=assets.recipient_keys)
            started = perf_counter()
            terms = query_terms(case.text)
            clear_started = perf_counter()
            clear = rank_text(assets.owner_reference, terms, algorithm)
            finished = perf_counter()
            ids = [record_id for record_id, _ in clear]
            results.append(EvaluationResult(
                case.text, algorithm, len(ids), len(relevant), precision_at(ids, relevant, 5),
                precision_at(ids, relevant, 10),
                {"clear": finished - clear_started, "total": finished - started},
            ))
            if not hybrid_first:
                hybrid = search(assets.provider, PHYSICIAN, case.text, algorithm, keys=assets.recipient_keys)
            ids = [hit.record_id for hit in hybrid.ranked]
            results.append(EvaluationResult(
                case.text, hybrid_name, len(ids), len(relevant), precision_at(ids, relevant, 5),
                precision_at(ids, relevant, 10), hybrid.timings,
                len({record_id for matches in hybrid.matches.values() for record_id in matches}),
            ))
    return results
