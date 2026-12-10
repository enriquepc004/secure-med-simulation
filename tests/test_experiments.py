"""Verify shared workloads, reporting, and terminal exports on small batches."""

import json
from dataclasses import replace
from io import BytesIO
from unittest.mock import patch
from zipfile import ZipFile

import pytest

import src.experiments as experiments
from src.experiment_reports import archive, build_artifacts
from src.run_experiments import main


@pytest.fixture(scope="module")
def small_config():
    return experiments.ExperimentConfig(
        sizes=(8, 12), seed=42, repetitions=2, k_values=(2, 3), t_values=(0.2, 0),
        reference_k=2, reference_t=0.2, challenge_sizes=(1, 100),
        deletion_percentages=(0, 100), remote_repetitions=3, block_size=128,
    )


@pytest.fixture(scope="module")
def small_run(small_config):
    with (
        patch.object(experiments, "encrypt_table", wraps=experiments.encrypt_table) as encrypt,
        patch.object(experiments, "anonymize_records", wraps=experiments.anonymize_records) as anonymize,
        patch.object(experiments, "reconstruct", wraps=experiments.reconstruct) as reconstruct,
        patch.object(experiments, "verify_records", wraps=experiments.verify_records) as verify,
        patch.object(experiments, "execute_challenge", wraps=experiments.execute_challenge) as challenge,
        patch.object(experiments, "evaluate_search", wraps=experiments.evaluate_search) as search,
    ):
        run = experiments.run_experiments(small_config)
    assert encrypt.call_count == len(small_config.sizes) * 2 * (small_config.repetitions + 1)
    assert anonymize.call_count == 4 * (small_config.repetitions + 1)
    assert reconstruct.called and verify.called and challenge.called and search.called
    return run


@pytest.mark.parametrize("changes", [
    {"sizes": ()}, {"sizes": (10001,)}, {"sizes": (10, 10)}, {"seed": -1},
    {"repetitions": 0}, {"remote_repetitions": 0}, {"reference_k": 8, "sizes": (5, 100)},
    {"k_values": (3, 10_001)}, {"t_values": (float("nan"),)}, {"reference_t": 1.1},
    {"deletion_percentages": (105,)}, {"challenge_sizes": (0,)}, {"selected": ("otro",)},
    {"remote_table": "T"}, {"block_size": 0},
])
def test_config_validation(changes):
    with pytest.raises(ValueError):
        experiments.ExperimentConfig(**changes)


def test_savings_and_sample_statistics():
    assert experiments.savings_percent(60, 100) == 40
    assert experiments.savings_percent(120, 100) == pytest.approx(-20)
    with pytest.raises(ValueError):
        experiments.savings_percent(0, 0)
    rows = [
        experiments.Measurement("cifrado", index, {"size": 20}, {"full_ms": value})
        for index, value in enumerate((2, 4, 6), 1)
    ]
    result = experiments.summarize(rows)[0]
    assert (result["samples"], result["mean"], result["median"], result["stddev"]) == (3, 4, 4, 2)
    assert (result["min"], result["max"], result["sum"]) == (2, 6, 12)


def test_small_run_uses_requested_conditions_and_reports_outcomes(small_run):
    assert not small_run.failures
    rows = small_run.measurements
    assert {row.experiment for row in rows} == set(experiments.EXPERIMENTS)
    assert all(row.repetition > 0 for row in rows)
    cipher = [row for row in rows if row.experiment == "cifrado"]
    assert len(cipher) == 4
    assert all(row.metrics["full_input_bytes"] > row.metrics["selective_input_bytes"] for row in cipher)
    anonymity = [row for row in rows if row.experiment == "anonimizacion"]
    assert len(anonymity) == 8
    assert all(row.conditions["size"] == 12 and row.conditions["age_level"] for row in anonymity)
    assert all(row.metrics["min_class"] >= row.conditions["k"] for row in anonymity)
    reconstruction = [row for row in rows if row.experiment == "reconstruccion"]
    assert {row.conditions["mode"] for row in reconstruction} == {"Tp", "Ts", "T"}
    assert all(row.metrics["equal"] == 1 and row.metrics["recovered"] == row.conditions["size"] for row in reconstruction)
    local = [row for row in rows if row.experiment == "integridad_local" and row.conditions.get("scenario")]
    assert all(row.metrics["detected"] == row.metrics["introduced"] for row in local)
    remote = [row for row in rows if row.experiment == "integridad_remota" and row.outcome]
    for row in remote:
        expected = 1 if row.conditions["deletion_percent"] == 100 else 0
        assert row.metrics["theory"] == row.metrics["missing"] == expected
        assert row.metrics["invalid_proof"] == 0
        assert row.conditions["checked"] <= row.conditions["blocks"]
    grouped = experiments.summarize(remote)
    assert {row["outcome"] for row in grouped if row["metric"] == "proof_ms"} == {"", "ausente", "aceptada"}
    hybrid = [row for row in rows if row.experiment == "busqueda" and "p5" in row.metrics]
    assert {row.conditions["mode"] for row in hybrid} == {"TF-IDF", "HS-T", "BM25", "HS-B"}
    assert all(0 <= row.metrics["p10"] <= 1 for row in hybrid)


def test_invalid_anonymization_and_other_errors_leave_valid_results(small_config, monkeypatch):
    config = replace(small_config, repetitions=1, selected=("anonimizacion", "cifrado"))
    anonymize = experiments.anonymize_records

    def reject_one(records, k, t):
        if k == 3:
            raise ValueError("sensitive exception text")
        return anonymize(records, k, t)

    def fail_encryption(records, columns, encryptor):
        if len(records) == 8:
            raise RuntimeError("sensitive exception text")
        return encrypt_table(records, columns, encryptor)

    encrypt_table = experiments.encrypt_table
    monkeypatch.setattr(experiments, "anonymize_records", reject_one)
    monkeypatch.setattr(experiments, "encrypt_table", fail_encryption)
    run = experiments.run_experiments(config)
    assert any("Sin generalización válida" in row.reason and row.conditions["k"] == 3 for row in run.failures)
    assert any(row.reason == "RuntimeError" for row in run.failures)
    assert any(row.experiment == "cifrado" and row.conditions["size"] == 12 for row in run.measurements)
    assert any(row.experiment == "anonimizacion" for row in run.measurements)
    assert "sensitive exception text" not in repr(run.failures)


def test_artifacts_contain_tables_figures_and_no_secret_material(small_run):
    files = build_artifacts(small_run)
    names = {path for path in files if path.endswith(".png")}
    assert len(names) == 22
    assert all(files[path].startswith(b"\x89PNG\r\n\x1a\n") for path in names)
    configuration = json.loads(files["configuracion_experimental.json"])
    assert configuration["config"]["seed"] == 42
    assert configuration["environment"]["python"]
    clean = b"\n".join(content for name, content in files.items() if not name.endswith(".png")).lower()
    for forbidden in (b"private key", b"wrapped_key", b"participant_key", b"recipient_key", b"record_id"):
        assert forbidden not in clean
    with ZipFile(BytesIO(archive(files))) as zipped:
        assert set(zipped.namelist()) == files.keys()
        assert zipped.testzip() is None


def test_cli_accepts_exported_format_and_writes_selected_results(tmp_path):
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"config": {"sizes": [8], "repetitions": 1}}))
    target = tmp_path / "output"
    assert main(["--config", str(config), "--experiments", "cifrado", "--output", str(target)]) == 0
    assert (target / "resultados_securemed.zip").exists()
    manifest = json.loads((target / "configuracion_experimental.json").read_bytes())
    assert manifest["config"]["sizes"] == [8]
    assert manifest["config"]["selected"] == ["cifrado"]
