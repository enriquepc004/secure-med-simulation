"""Algebraic, sampling and state checks over synthetic bytes."""

import json
from math import comb, gcd, sqrt
from random import Random

import pytest

import src.remote_integrity as remote


@pytest.fixture(scope="module")
def parameters():
    return remote.setup()


@pytest.fixture(scope="module")
def owner(parameters):
    public, private = parameters
    blocks = remote.split_blocks(bytes(range(200)), 10)
    return remote.Owner(public, remote.tag_blocks(blocks, public, private)), blocks


def test_split_preserves_bytes_and_embedded_zeros() -> None:
    data = b"\x00abc\x00\x00xyz"
    blocks = remote.split_blocks(data, 4)
    assert blocks == (b"\x00abc", b"\x00\x00xy", b"z")
    assert b"".join(blocks) == data
    assert remote.block_integer(b"\x00x") != remote.block_integer(b"x")
    for data, block_size in [(b"", 4), (b"x", 0), (b"x", True)]:
        with pytest.raises(ValueError):
            remote.split_blocks(data, block_size)


def test_setup_uses_distinct_safe_primes_and_full_order_generator(parameters) -> None:
    public, private = parameters
    p, q = private.p, private.q
    assert p != q
    assert p * q == public.modulus
    assert public.modulus.bit_length() == remote.MODULUS_BITS
    assert p % 4 == q % 4 == 3
    for prime in (p, q, (p - 1) // 2, (q - 1) // 2):
        assert remote._probable_prime(prime)
        assert pow(2, prime - 1, prime) == 1
    generator = public.generator
    assert gcd(generator, public.modulus) == 1
    assert pow(generator, private.order, public.modulus) == 1
    assert pow(generator, (p - 1) // 2, public.modulus) != 1
    assert pow(generator, (q - 1) // 2, public.modulus) != 1


def test_taggen_matches_raw_exponent_and_trial_uses_only_public_messages(owner) -> None:
    verifier, blocks = owner
    public = verifier.public
    assert verifier.tags == tuple(
        pow(public.generator, remote.block_integer(block), public.modulus) for block in blocks
    )
    challenge, secret = remote.make_challenge(public, len(blocks), 7)
    assert json.loads(challenge.to_bytes()).keys() == {"c", "r", "g_s"}
    assert challenge.generator_power == pow(public.generator, secret, public.modulus)
    indices = remote.selected_indices(challenge, len(blocks))
    assert len(set(indices)) == len(indices) == 7
    assert all(1 <= index <= len(blocks) for index in indices)
    store = dict(enumerate(blocks, start=1))
    proof = remote.generate_proof(public, store, len(blocks), challenge)
    exponent = sum(index * remote.block_integer(store[index]) for index in indices)
    assert proof.value == pow(challenge.generator_power, exponent, public.modulus)
    assert json.loads(proof.to_bytes()) == {"R": hex(proof.value)}
    assert remote.check_proof(verifier, challenge, secret, proof) == (proof.value, True)


def test_all_indices_selected_exactly_once_and_selection_is_reproducible(owner) -> None:
    verifier, blocks = owner
    challenge = remote.Challenge(len(blocks), bytes(range(16)), verifier.public.generator)
    first = remote.selected_indices(challenge, len(blocks))
    assert set(first) == set(range(1, len(blocks) + 1))
    assert first == remote.selected_indices(challenge, len(blocks))
    with pytest.raises(ValueError):
        remote.selected_indices(remote.Challenge(0, b"seed", 3), len(blocks))


def test_omitted_versus_sampled_loss_and_sampled_alteration(owner) -> None:
    verifier, blocks = owner
    public = verifier.public
    secret = 5
    challenge = remote.Challenge(3, bytes(range(16)), pow(public.generator, secret, public.modulus))
    sampled = remote.selected_indices(challenge, len(blocks))
    outside = next(index for index in range(1, len(blocks) + 1) if index not in sampled)
    store = dict(enumerate(blocks, start=1))
    del store[outside]
    proof = remote.generate_proof(public, store, len(blocks), challenge)
    assert remote.check_proof(verifier, challenge, secret, proof)[1]
    affected = sampled[0]
    store[affected] += b"!"
    proof = remote.generate_proof(public, store, len(blocks), challenge)
    assert proof.value is not None
    assert not remote.check_proof(verifier, challenge, secret, proof)[1]
    del store[affected]
    proof = remote.generate_proof(public, store, len(blocks), challenge)
    assert proof.value is None
    assert not remote.check_proof(verifier, challenge, secret, proof)[1]


@pytest.mark.parametrize(("total", "deleted", "count"), [(10, 3, 4), (12, 1, 3), (10_000_000, 1, 5)])
def test_probability_matches_combinatorial_definition(total, deleted, count) -> None:
    result = remote.detection_probability(total, deleted, count)
    expected = (comb(total, count) - comb(total - deleted, count)) / comb(total, count)
    assert result.exact == pytest.approx(expected, rel=1e-13)
    assert result.lower <= result.exact + 1e-15 <= result.upper + 1e-15
    if total < 100:
        assert result.lower == pytest.approx(1 - ((total - deleted) / total) ** count)


@pytest.mark.parametrize(
    ("total", "deleted", "count", "expected"), [(10, 0, 7, 0), (1, 1, 1, 1), (10, 3, 8, 1), (1, 1, 0, 0)]
)
def test_probability_boundaries(total, deleted, count, expected) -> None:
    assert remote.detection_probability(total, deleted, count) == remote.DetectionProbability(expected)


@pytest.mark.parametrize("parameters", [(0, 0, 0), (5, -1, 3), (5, 6, 3), (5, 0, 6), (5, 0, True)])
def test_invalid_probability_inputs(parameters) -> None:
    with pytest.raises(ValueError):
        remote.detection_probability(*parameters)


def test_experiment_runs_real_challenges_with_reproducible_sampling(owner, monkeypatch) -> None:
    verifier, blocks = owner
    rng = Random(9342)
    monkeypatch.setattr(remote, "token_bytes", rng.randbytes)
    monkeypatch.setattr(remote, "randbelow", rng.randrange)
    provider = dict(enumerate(blocks[3:], start=4))
    repetitions = 200
    for point in remote.run_experiments(verifier, provider, [1, 4, 10], repetitions):
        assert point.failed == point.deleted_hits
        assert point.mean_seconds > 0
        assert point.mean_communication_bytes > 0
        # Four standard errors for binomial hit counts with this fixed stream.
        tolerance = 4 * sqrt(point.theory * (1 - point.theory) / repetitions)
        assert abs(point.difference) <= tolerance


def test_damage_keeps_references_and_restoration_clears_results(parameters, monkeypatch) -> None:
    monkeypatch.setattr(remote, "setup", lambda: parameters)
    data = b"four blocks" * 4
    demo = remote.prepare_remote(remote.RemoteScope("partition", "Ta", 11), data)
    original = demo.provider_blocks.copy()
    tags = demo.owner.tags
    demo.last_result = remote.execute_challenge(demo.owner, demo.provider_blocks, 2)
    demo.experiments = remote.run_experiments(demo.owner, demo.provider_blocks, [2], 2)
    demo.simulate(1, 2)
    assert demo.deleted_count == 1
    assert demo.altered_count == 2
    assert demo.owner.tags == tags
    assert b"".join(demo.legitimate) == data
    assert demo.provider_blocks[2] != original[2]
    assert demo.last_result is None and not demo.experiments
    demo.simulate(0, 0)
    assert demo.provider_blocks == original
    assert demo.owner.tags == tags
    clean = remote.execute_challenge(demo.owner, demo.provider_blocks, len(tags))
    assert clean.accepted
    assert clean.communication_bytes == clean.challenge_bytes + clean.response_bytes
    assert clean.total_seconds > 0
