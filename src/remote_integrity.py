"""Didactic remote integrity checks over a simulated file and provider."""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from hmac import digest
from math import expm1, gcd, log, log1p
from secrets import randbelow, randbits, token_bytes
from time import perf_counter


MODULUS_BITS = 512
SEED_BYTES = 16
_SMALL_PRIMES = (
    3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71, 73,
    79, 83, 89, 97,
)


@dataclass(frozen=True)
class PublicParameters:
    modulus: int
    generator: int


@dataclass(frozen=True)
class PrivateParameters:
    p: int = field(repr=False)
    q: int = field(repr=False)

    @property
    def order(self) -> int:
        return ((self.p - 1) // 2) * ((self.q - 1) // 2)


def _probable_prime(value: int) -> bool:
    if value < 2 or value % 2 == 0:
        return value == 2
    for prime in _SMALL_PRIMES:
        if value % prime == 0:
            return value == prime
    odd = value - 1
    shifts = 0
    while odd % 2 == 0:
        odd //= 2
        shifts += 1
    for _ in range(32):
        x = pow(randbelow(value - 3) + 2, odd, value)
        if x in (1, value - 1):
            continue
        for _ in range(shifts - 1):
            x = x * x % value
            if x == value - 1:
                break
        else:
            return False
    return True


def _safe_prime(bits: int) -> int:
    while True:
        # Two leading bits ensure that the product has the stated modulus width.
        half = (3 << (bits - 3)) | randbits(bits - 3) | 1
        prime = 2 * half + 1
        if any(half % small == 0 or prime % small == 0 for small in _SMALL_PRIMES):
            continue
        if _probable_prime(half) and _probable_prime(prime):
            return prime


def setup() -> tuple[PublicParameters, PrivateParameters]:
    """Generate an independent, teaching-size RSA modulus and a QR generator."""
    p, q = _safe_prime(MODULUS_BITS // 2), _safe_prime(MODULUS_BITS // 2)
    while p == q:
        q = _safe_prime(MODULUS_BITS // 2)
    modulus = p * q
    while True:
        candidate = randbelow(modulus - 2) + 2
        if gcd(candidate, modulus) != 1:
            continue
        generator = pow(candidate, 2, modulus)
        if pow(generator, (p - 1) // 2, modulus) != 1 and pow(generator, (q - 1) // 2, modulus) != 1:
            return PublicParameters(modulus, generator), PrivateParameters(p, q)


def split_blocks(data: bytes, block_size: int) -> tuple[bytes, ...]:
    if type(block_size) is not int or block_size < 1:
        raise ValueError("El tamaño del bloque debe ser un entero positivo.")
    if not data:
        raise ValueError("El archivo debe contener datos.")
    return tuple(data[start : start + block_size] for start in range(0, len(data), block_size))


def block_integer(block: bytes) -> int:
    """A leading 1 preserves length and any leading zeros."""
    return int.from_bytes(b"\x01" + block, "big")


def tag_blocks(
    blocks: Sequence[bytes], public: PublicParameters, private: PrivateParameters
) -> tuple[int, ...]:
    # Only the owner knows the order. Reducing the exponent leaves the tag unchanged.
    order = private.order
    return tuple(pow(public.generator, block_integer(block) % order, public.modulus) for block in blocks)


@dataclass(frozen=True)
class Owner:
    public: PublicParameters
    tags: tuple[int, ...]

    @property
    def tag_bytes(self) -> int:
        width = (self.public.modulus.bit_length() + 7) // 8
        return width * len(self.tags)


def _json_bytes(values: dict) -> bytes:
    return json.dumps(values, separators=(",", ":")).encode("ascii")


@dataclass(frozen=True)
class Challenge:
    count: int
    seed: bytes
    generator_power: int

    def to_bytes(self) -> bytes:
        return _json_bytes({"c": self.count, "r": self.seed.hex(), "g_s": hex(self.generator_power)})


@dataclass(frozen=True)
class Proof:
    value: int | None

    def to_bytes(self) -> bytes:
        return _json_bytes({"R": hex(self.value) if self.value is not None else None})


def _validate_sample(total: int, count: int) -> None:
    if type(total) is not int or total < 1 or type(count) is not int or not 1 <= count <= total:
        raise ValueError("El desafío requiere entre 1 y el número total de bloques.")


def make_challenge(public: PublicParameters, total: int, count: int) -> tuple[Challenge, int]:
    _validate_sample(total, count)
    seed = token_bytes(SEED_BYTES)
    while not any(seed):
        seed = token_bytes(SEED_BYTES)
    while True:
        secret = randbelow(public.modulus - 1) + 1
        power = pow(public.generator, secret, public.modulus)
        if power != 1:
            return Challenge(count, seed, power), secret


def selected_indices(challenge: Challenge, total: int) -> tuple[int, ...]:
    """Sample without replacement using HMAC output and a partial Fisher–Yates shuffle."""
    _validate_sample(total, challenge.count)
    swaps = {}
    counter = 0
    indices = []
    domain = 1 << 256
    for remaining in range(total, total - challenge.count, -1):
        limit = domain - domain % remaining
        while True:
            raw = digest(challenge.seed, counter.to_bytes(16, "big"), "sha256")
            counter += 1
            draw = int.from_bytes(raw, "big")
            if draw < limit:
                break
        position = draw % remaining
        indices.append(swaps.get(position, position) + 1)
        swaps[position] = swaps.get(remaining - 1, remaining - 1)
    return tuple(indices)


def generate_proof(
    public: PublicParameters, blocks: Mapping[int, bytes], total: int, challenge: Challenge
) -> Proof:
    indices = selected_indices(challenge, total)
    try:
        exponent = sum(index * block_integer(blocks[index]) for index in indices)
    except KeyError:
        return Proof(None)
    return Proof(pow(challenge.generator_power, exponent, public.modulus))


def check_proof(
    owner: Owner, challenge: Challenge, secret: int, proof: Proof
) -> tuple[int, bool]:
    modulus = owner.public.modulus
    product = 1
    for index in selected_indices(challenge, len(owner.tags)):
        product = product * pow(owner.tags[index - 1], index, modulus) % modulus
    expected = pow(product, secret, modulus)
    return expected, proof.value == expected


@dataclass(frozen=True)
class DetectionProbability:
    exact: float
    lower: float | None = None
    upper: float | None = None


def _log_survival(removed: int, total: int) -> float:
    if removed <= total // 2:
        return log1p(-removed / total)
    return log((total - removed) / total)


def detection_probability(total: int, deleted: int, count: int) -> DetectionProbability:
    if (
        type(total) is not int or total < 1
        or type(deleted) is not int or not 0 <= deleted <= total
        or type(count) is not int or not 0 <= count <= total
    ):
        raise ValueError("La probabilidad requiere n ≥ 1 y 0 ≤ d, c ≤ n.")
    if not deleted or not count:
        return DetectionProbability(0.0)
    if count > total - deleted:
        return DetectionProbability(1.0)

    # Swapping c and d leaves the no-hit probability unchanged and shortens the sum.
    draws, removed = sorted((count, deleted))
    log_miss = sum(_log_survival(removed, total - i) for i in range(draws))
    return DetectionProbability(
        -expm1(log_miss),
        -expm1(count * _log_survival(deleted, total)),
        -expm1(count * _log_survival(deleted, total - count + 1)),
    )


@dataclass(frozen=True)
class ChallengeResult:
    indices: tuple[int, ...]
    proof: Proof
    expected: int
    accepted: bool
    challenge_seconds: float
    proof_seconds: float
    check_seconds: float
    total_seconds: float
    challenge_bytes: int
    response_bytes: int

    @property
    def communication_bytes(self) -> int:
        return self.challenge_bytes + self.response_bytes


def execute_challenge(owner: Owner, provider_blocks: Mapping[int, bytes], count: int) -> ChallengeResult:
    total = len(owner.tags)
    started = perf_counter()
    challenge, secret = make_challenge(owner.public, total, count)
    challenge_wire = challenge.to_bytes()
    challenge_finished = perf_counter()
    proof = generate_proof(owner.public, provider_blocks, total, challenge)
    response_wire = proof.to_bytes()
    proof_finished = perf_counter()
    expected, accepted = check_proof(owner, challenge, secret, proof)
    finished = perf_counter()
    return ChallengeResult(
        selected_indices(challenge, total), proof, expected, accepted,
        challenge_finished - started, proof_finished - challenge_finished,
        finished - proof_finished, finished - started, len(challenge_wire), len(response_wire),
    )


@dataclass(frozen=True)
class ExperimentPoint:
    count: int
    repetitions: int
    accepted: int
    deleted_hits: int
    theory: float
    mean_seconds: float
    mean_communication_bytes: float

    @property
    def failed(self) -> int:
        return self.repetitions - self.accepted

    @property
    def observed_detection(self) -> float:
        return self.deleted_hits / self.repetitions

    @property
    def difference(self) -> float:
        return self.observed_detection - self.theory


def run_experiments(
    owner: Owner, provider_blocks: Mapping[int, bytes], counts: Sequence[int], repetitions: int
) -> list[ExperimentPoint]:
    if type(repetitions) is not int or repetitions < 1:
        raise ValueError("Indica un número positivo de repeticiones.")
    total = len(owner.tags)
    deleted = total - len(provider_blocks)
    points = []
    for count in sorted(set(counts)):
        _validate_sample(total, count)
        theory = detection_probability(total, deleted, count).exact
        accepted = missing = communication = 0
        elapsed = 0.0
        for _ in range(repetitions):
            outcome = execute_challenge(owner, provider_blocks, count)
            accepted += outcome.accepted
            missing += outcome.proof.value is None
            elapsed += outcome.total_seconds
            communication += outcome.communication_bytes
        points.append(ExperimentPoint(
            count, repetitions, accepted, missing, theory, elapsed / repetitions,
            communication / repetitions,
        ))
    return points


@dataclass(frozen=True)
class RemoteScope:
    partition_id: str
    table: str
    block_size: int


@dataclass
class RemoteDemo:
    scope: RemoteScope
    file_size: int
    legitimate: tuple[bytes, ...] = field(repr=False)
    provider_blocks: dict[int, bytes] = field(repr=False)
    owner: Owner
    setup_seconds: float
    tag_seconds: float
    altered_count: int = 0
    last_result: ChallengeResult | None = None
    experiments: list[ExperimentPoint] = field(default_factory=list)

    @property
    def deleted_count(self) -> int:
        return len(self.legitimate) - len(self.provider_blocks)

    def clear_results(self) -> None:
        self.last_result = None
        self.experiments.clear()

    def simulate(self, deleted: int, altered: int) -> None:
        if (
            type(deleted) is not int or type(altered) is not int
            or deleted < 0 or altered < 0 or deleted + altered > len(self.legitimate)
        ):
            raise ValueError("La suma de bloques eliminados y alterados excede el archivo.")
        self.provider_blocks = dict(enumerate(self.legitimate[deleted:], start=deleted + 1))
        for index in range(deleted + 1, deleted + altered + 1):
            block = self.provider_blocks[index]
            self.provider_blocks[index] = block[:-1] + bytes([block[-1] ^ 1])
        self.altered_count = altered
        self.clear_results()


def prepare_remote(scope: RemoteScope, data: bytes) -> RemoteDemo:
    blocks = split_blocks(data, scope.block_size)
    started = perf_counter()
    public, private = setup()
    setup_finished = perf_counter()
    tags = tag_blocks(blocks, public, private)
    tag_finished = perf_counter()
    return RemoteDemo(
        scope, len(data), blocks, dict(enumerate(blocks, start=1)),
        Owner(public, tags), setup_finished - started, tag_finished - setup_finished,
    )
