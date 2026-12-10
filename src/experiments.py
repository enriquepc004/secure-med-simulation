"""Repeat the SecureMed workloads and retain only experimental measurements."""

import ctypes
import os
import platform
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from statistics import mean, median, stdev
from time import perf_counter

from src.anonymization import anonymize_records
from src.dataset import MAX_RECORDS, MAX_SEED, MedicalRecord, generate_records
from src.encryption import AttributeEncryptor, encode_attribute
from src.hybrid_search import OWNER, evaluate_search, prepare_search
from src.local_integrity import METHODS, prepare_integrity, verify_records
from src.partition import ALL_DATA_COLUMNS, TABLE_COLUMNS, PartitionResult, encrypt_table, partition_records
from src.reconstruction import PROFILE_MODES, reconstruct, verify_against_original
from src.remote_integrity import (
    RemoteDemo, RemoteScope, detection_probability, execute_challenge, prepare_remote,
)


EXPERIMENTS = {
    "cifrado": "Partición y cifrado",
    "anonimizacion": "Anonimización",
    "reconstruccion": "Reconstrucción",
    "integridad_local": "Integridad local",
    "integridad_remota": "Integridad remota",
    "busqueda": "Búsqueda híbrida",
}
AUTHORIZED_MODES = {mode: profile for profile, mode in PROFILE_MODES.items() if mode}
Scalar = str | int | float
Progress = Callable[[int, int, str], None]


@dataclass(frozen=True)
class ExperimentConfig:
    sizes: tuple[int, ...] = (100, 1_000, 5_000, 10_000)
    seed: int = 42
    repetitions: int = 5
    k_values: tuple[int, ...] = (2, 5, 10, 25, 50, 100)
    t_values: tuple[float, ...] = (1.0, 0.50, 0.20, 0.10, 0.05)
    reference_k: int = 5
    reference_t: float = 0.20
    challenge_sizes: tuple[int, ...] = (1, 5, 20, 50)
    deletion_percentages: tuple[float, ...] = (1.0, 5.0, 10.0, 20.0)
    remote_repetitions: int = 100
    remote_table: str = "Tp"
    block_size: int = 1024
    selected: tuple[str, ...] = tuple(EXPERIMENTS)

    def __post_init__(self) -> None:
        _numbers(self.sizes, "Tamaños de lote", 1, MAX_RECORDS, integer=True)
        if type(self.seed) is not int or not 0 <= self.seed <= MAX_SEED:
            raise ValueError(f"La semilla debe ser un entero entre 0 y {MAX_SEED}.")
        for value in (self.repetitions, self.remote_repetitions, self.block_size):
            if type(value) is not int or value < 1:
                raise ValueError("Las repeticiones y el tamaño de bloque deben ser enteros positivos.")
        if not self.selected or len(set(self.selected)) != len(self.selected) or any(
            name not in EXPERIMENTS for name in self.selected
        ):
            raise ValueError("Selecciona al menos un experimento reconocido y sin duplicados.")
        if "anonimizacion" in self.selected:
            _numbers(self.k_values, "Valores de k", 1, max(self.sizes), integer=True)
            _numbers(self.t_values, "Valores de t", 0, 1)
        if set(self.selected) - {"cifrado"}:
            reference_size = (
                min(self.sizes) if {"reconstruccion", "integridad_local"} & set(self.selected)
                else max(self.sizes)
            )
            _numbers((self.reference_k,), "k de referencia", 1, reference_size, integer=True)
            _numbers((self.reference_t,), "t de referencia", 0, 1)
        if "integridad_remota" in self.selected:
            _numbers(self.challenge_sizes, "Tamaños de desafío", 1, float("inf"), integer=True)
            _numbers(self.deletion_percentages, "Porcentajes de eliminación", 0, 100)
            if self.remote_table not in TABLE_COLUMNS:
                raise ValueError("Selecciona Tp, Ta o Te para la integridad remota.")

    @classmethod
    def from_mapping(cls, parameters: Mapping) -> "ExperimentConfig":
        values = dict(parameters)
        for name in ("sizes", "k_values", "t_values", "challenge_sizes", "deletion_percentages", "selected"):
            if name in values:
                values[name] = tuple(values[name])
        return cls(**values)


def _numbers(values: tuple, label: str, minimum: float, maximum: float, *, integer: bool = False) -> None:
    types = (int,) if integer else (int, float)
    if not values or any(type(value) not in types or not minimum <= value <= maximum for value in values):
        bound = f" entre {minimum} y {maximum}" if maximum != float("inf") else f" desde {minimum}"
        raise ValueError(f"{label} requiere valores{bound}.")
    if len(set(values)) != len(values):
        raise ValueError(f"{label} contiene duplicados.")


def preset(name: str) -> ExperimentConfig:
    if name == "rapida":
        return ExperimentConfig(
            sizes=(100, 1_000), repetitions=3, k_values=(2, 5, 10, 25),
            t_values=(1.0, 0.20, 0.05), challenge_sizes=(1, 5, 20),
            deletion_percentages=(5.0, 20.0), remote_repetitions=15,
        )
    if name == "completa":
        return ExperimentConfig()
    raise ValueError("La configuración debe ser rapida o completa.")


@dataclass(frozen=True)
class Measurement:
    experiment: str
    repetition: int
    conditions: dict[str, Scalar]
    metrics: dict[str, float | int]
    outcome: str | None = None


@dataclass(frozen=True)
class Failure:
    experiment: str
    repetition: int
    conditions: dict[str, Scalar]
    reason: str


@dataclass
class ExperimentRun:
    config: ExperimentConfig
    environment: dict
    measurements: list[Measurement] = field(default_factory=list)
    failures: list[Failure] = field(default_factory=list)


def _ram_bytes() -> int | None:
    if os.name == "nt":
        class MemoryStatus(ctypes.Structure):
            _fields_ = [
                ("length", ctypes.c_uint32), ("load", ctypes.c_uint32),
                ("physical", ctypes.c_uint64), ("remaining", ctypes.c_uint64),
                ("page", ctypes.c_uint64), ("page_remaining", ctypes.c_uint64),
                ("virtual", ctypes.c_uint64), ("virtual_remaining", ctypes.c_uint64),
                ("extended", ctypes.c_uint64),
            ]

        status = MemoryStatus()
        status.length = ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return status.physical
    elif hasattr(os, "sysconf"):
        try:
            memory = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
            return memory if memory > 0 else None
        except (OSError, ValueError):
            pass
    return None


def _processor() -> str | None:
    if os.name == "nt":
        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
            ) as cpu:
                return winreg.QueryValueEx(cpu, "ProcessorNameString")[0].strip()
        except OSError:
            pass
    return platform.processor() or None


def environment() -> dict:
    packages = {}
    for package in ("streamlit", "cryptography", "pandas", "numpy", "faker", "matplotlib"):
        try:
            packages[package] = version(package)
        except PackageNotFoundError:
            packages[package] = None
    return {
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "os": platform.platform(),
        "python": platform.python_version(),
        "processor": _processor(),
        "logical_cpus": os.cpu_count(),
        "ram_bytes": _ram_bytes(),
        "libraries": packages,
    }


def savings_percent(selective: float, full: float) -> float:
    if full <= 0:
        raise ValueError("El tiempo completo debe ser mayor que cero.")
    return (1 - selective / full) * 100


def summarize(measurements: Iterable[Measurement]) -> list[dict[str, Scalar]]:
    grouped = defaultdict(list)
    for row in measurements:
        conditions = tuple(sorted(row.conditions.items()))
        for metric, value in row.metrics.items():
            grouped[row.experiment, conditions, "", metric].append(value)
            if row.outcome and (metric.endswith("_ms") or metric == "communication_bytes"):
                grouped[row.experiment, conditions, row.outcome, metric].append(value)
    return [
        {
            "experiment": experiment, **dict(conditions), "outcome": outcome, "metric": metric,
            "samples": len(values), "sum": sum(values), "mean": mean(values), "median": median(values),
            "stddev": stdev(values) if len(values) > 1 else 0.0, "min": min(values), "max": max(values),
        }
        for (experiment, conditions, outcome, metric), values in grouped.items()
    ]


def _timings_ms(timings: Mapping[str, float]) -> dict[str, float]:
    return {f"{name}_ms": value * 1000 for name, value in timings.items()}


def _encryption(records: list[MedicalRecord], repetition: int) -> dict[str, float | int]:
    fields = {"full": ALL_DATA_COLUMNS, "selective": TABLE_COLUMNS["Te"]}
    order = tuple(fields) if repetition % 2 else tuple(reversed(fields))
    metrics = {}
    for mode in order:
        columns = fields[mode]
        encryptor = AttributeEncryptor()
        started = perf_counter()
        encrypted = encrypt_table(records, columns, encryptor)
        metrics[f"{mode}_ms"] = (perf_counter() - started) * 1000
        metrics[f"{mode}_input_bytes"] = sum(
            len(encode_attribute(row[column])) for row in records for column in columns
        )
        metrics[f"{mode}_encrypted_bytes"] = sum(
            len(row[column]) for row in encrypted for column in columns
        )
        del encrypted
    metrics["savings_percent"] = savings_percent(metrics["selective_ms"], metrics["full_ms"])
    return metrics


def _privacy(records: list[MedicalRecord], k: int, t: float) -> tuple[dict, dict]:
    started = perf_counter()
    result = anonymize_records(records, k, t)
    elapsed = (perf_counter() - started) * 1000
    age, sex, geography = result.levels
    return (
        {"age_level": age, "sex_level": sex, "geography_level": geography},
        {"classes": result.class_count, "min_class": result.smallest_class,
         "gcp": result.gcp, "max_distance": result.max_distance, "total_ms": elapsed},
    )


def _reconstruction(
    partition: PartitionResult, records: list[MedicalRecord], conditions: dict, repetition: int,
) -> Iterable[Measurement]:
    modes = tuple(AUTHORIZED_MODES)
    for mode in (modes if repetition % 2 else modes[::-1]):
        recovered = reconstruct(partition, AUTHORIZED_MODES[mode], mode)
        phases = _timings_ms(recovered.timings)
        started = perf_counter()
        try:
            verify_against_original(recovered, partition, records)
            equal = 1
        except ValueError:
            equal = 0
        phases["original_validation_ms"] = (perf_counter() - started) * 1000
        if recovered.decryption_savings_percent is not None:
            phases["savings_percent"] = recovered.decryption_savings_percent
        yield Measurement(
            "reconstruccion", repetition, {**conditions, "mode": mode},
            {**phases, "recovered": len(recovered.rows), "equal": equal},
        )


def _local_integrity(
    partition: PartitionResult, records: list[MedicalRecord], conditions: dict, repetition: int,
) -> Iterable[Measurement]:
    view = reconstruct(partition, AUTHORIZED_MODES["T"], "T", benchmark_full=False)
    verify_against_original(view, partition, records)
    order = tuple(METHODS)
    if not repetition % 2:
        order = order[::-1]
    demo = prepare_integrity(view, method_order=order)
    changes = max(1, round(len(view.rows) * 0.01))
    for row in demo.received[:changes]:
        row["diagnosis"] += " · cambio de prueba"
    for method in order:
        references = demo.references[method]
        yield Measurement(
            "integridad_local", repetition, {**conditions, "method": METHODS[method], "stage": "references"},
            {"generation_ms": references.seconds * 1000, "reference_bytes": references.size_bytes},
        )
        scenarios = {"intactos": demo.legitimate, "modificados": demo.received}
        if not repetition % 2:
            scenarios = dict(reversed(tuple(scenarios.items())))
        for scenario, rows in scenarios.items():
            checked = verify_records(demo.scope, rows, references, key=demo.participant_key)
            yield Measurement(
                "integridad_local", repetition, {**conditions, "method": METHODS[method], "scenario": scenario},
                {
                    "verification_ms": checked.seconds * 1000, "verified": len(checked.checks),
                    "introduced": changes if scenario == "modificados" else 0, "detected": checked.detected,
                    "passed": checked.passed,
                },
            )


def _search(
    partition: PartitionResult, records: list[MedicalRecord], conditions: dict, repetition: int,
) -> Iterable[Measurement]:
    assets = prepare_search(partition, records, OWNER)
    prepared = assets.preparation
    sizes = (
        ("Tp", prepared.medical_seconds, prepared.medical_size),
        ("Protegido", prepared.protected_seconds, prepared.protected_size),
        ("T de referencia", prepared.reference_seconds, prepared.reference_size),
        ("Tp + protegido", prepared.medical_seconds + prepared.protected_seconds,
         prepared.medical_size + prepared.protected_size),
    )
    for name, seconds, size in sizes:
        yield Measurement(
            "busqueda", repetition, {**conditions, "index": name},
            {"construction_ms": seconds * 1000, "index_bytes": size},
        )
    evaluation = evaluate_search(assets, records, OWNER, hybrid_first=repetition % 2 == 0)
    by_mode = defaultdict(list)
    for item in evaluation:
        by_mode[item.mode].append(item)
        metrics = {
            **_timings_ms(item.timings), "results": item.result_count, "relevant": item.relevant_count,
            "p5": item.p5, "p10": item.p10,
        }
        if item.mode.startswith("HS-"):
            metrics["protected_matches"] = item.protected_count
        yield Measurement(
            "busqueda", repetition, {**conditions, "mode": item.mode, "query": item.query}, metrics,
        )
    for mode, items in by_mode.items():
        yield Measurement(
            "busqueda", repetition, {**conditions, "mode": mode, "query": "Media de consultas"},
            {
                "p5": mean(item.p5 for item in items), "p10": mean(item.p10 for item in items),
                "total_ms": 1000 * mean(item.timings["total"] for item in items),
            },
        )


class _Inputs:
    def __init__(self, config: ExperimentConfig) -> None:
        self.config = config
        self.records: dict[int, list[MedicalRecord]] = {}
        self.partitions: dict[int, PartitionResult] = {}

    def source(self, size: int) -> list[MedicalRecord]:
        if size not in self.records:
            self.records[size] = generate_records(size, self.config.seed)
        return self.records[size]

    def partition(self, size: int) -> PartitionResult:
        if size not in self.partitions:
            self.partitions[size] = partition_records(
                self.source(size), self.config.reference_k, self.config.reference_t
            )
        return self.partitions[size]


def _repetitions(
    run: ExperimentRun, name: str, conditions: dict, count: int,
    operation: Callable[[int], Iterable[Measurement]],
) -> None:
    for repetition in range(count + 1):
        try:
            for measurement in operation(repetition):
                if repetition:
                    run.measurements.append(measurement)
        except Exception as error:
            reason = type(error).__name__
            if name == "anonimizacion" and isinstance(error, ValueError):
                reason += " · Sin generalización válida para esta configuración"
            run.failures.append(Failure(name, repetition, conditions, reason))


def _remote(run: ExperimentRun, inputs: _Inputs, conditions: dict) -> None:
    config = run.config
    name = "integridad_remota"
    demo: RemoteDemo | None = None

    def prepare(repetition: int) -> Iterable[Measurement]:
        nonlocal demo
        partition = inputs.partition(conditions["size"])
        scope = RemoteScope(partition.cloud.partition_id, config.remote_table, config.block_size)
        started = perf_counter()
        prepared = prepare_remote(scope, partition.csv_exports[config.remote_table])
        elapsed = (perf_counter() - started) * 1000
        if repetition:
            demo = prepared
        yield Measurement(name, repetition, {**conditions, "stage": "preparation"}, {
            "preparation_ms": elapsed, "setup_ms": prepared.setup_seconds * 1000,
            "taggen_ms": prepared.tag_seconds * 1000, "file_bytes": prepared.file_size,
            "tag_bytes": prepared.owner.tag_bytes, "blocks": len(prepared.owner.tags),
        })

    _repetitions(run, name, conditions, config.repetitions, prepare)
    if demo is None:
        return
    total = len(demo.owner.tags)
    challenges = sorted({min(size, total) for size in config.challenge_sizes})
    for percentage in config.deletion_percentages:
        deleted = round(total * percentage / 100)
        demo.simulate(deleted, 0)
        for count in challenges:
            case = {
                **conditions, "stage": "challenge", "blocks": total, "checked": count,
                "deletion_percent": percentage, "deleted": deleted,
                "actual_deletion_percent": 100 * deleted / total,
            }
            theory = detection_probability(total, deleted, count).exact

            def challenge(repetition: int) -> Iterable[Measurement]:
                result = execute_challenge(demo.owner, demo.provider_blocks, count)
                missing = int(result.proof.value is None)
                accepted = int(result.accepted)
                incorrect = int(not accepted and not missing)
                outcome = "ausente" if missing else "incorrecta" if incorrect else "aceptada"
                yield Measurement(name, repetition, case, {
                    "theory": theory, "detection": missing, "difference": missing - theory,
                    "accepted": accepted, "rejected": 1 - accepted, "missing": missing,
                    "invalid_proof": incorrect,
                    "challenge_ms": result.challenge_seconds * 1000,
                    "proof_ms": result.proof_seconds * 1000, "check_ms": result.check_seconds * 1000,
                    "total_ms": result.total_seconds * 1000, "file_bytes": demo.file_size,
                    "challenge_bytes": result.challenge_bytes, "response_bytes": result.response_bytes,
                    "communication_bytes": result.communication_bytes,
                }, outcome)

            _repetitions(run, name, case, config.remote_repetitions, challenge)


def run_experiments(config: ExperimentConfig, progress: Progress | None = None) -> ExperimentRun:
    """Run one-factor sweeps without reading or mutating the interactive mission state."""
    run = ExperimentRun(config, environment())
    inputs = _Inputs(config)
    largest = max(config.sizes)
    fixed = {"k": config.reference_k, "t": config.reference_t}
    jobs = []
    for name in config.selected:
        if name == "anonimizacion":
            jobs.extend((name, {"size": largest, **fixed, "sweep": "k", "k": k}) for k in config.k_values)
            jobs.extend((name, {"size": largest, **fixed, "sweep": "t", "t": t}) for t in config.t_values)
        elif name == "integridad_remota":
            jobs.append((name, {"size": largest, **fixed, "table": config.remote_table, "block_size": config.block_size}))
        elif name == "busqueda":
            jobs.append((name, {"size": largest, **fixed}))
        else:
            jobs.extend((name, {"size": size, **(fixed if name != "cifrado" else {})}) for size in sorted(config.sizes))

    for index, (name, conditions) in enumerate(jobs):
        if progress is not None:
            progress(index, len(jobs), f"{EXPERIMENTS[name]} · {conditions['size']} historiales")
        if name == "integridad_remota":
            try:
                _remote(run, inputs, conditions)
            except Exception as error:
                run.failures.append(Failure(name, 0, conditions, type(error).__name__))
            continue

        def measure(repetition: int) -> Iterable[Measurement]:
            size = conditions["size"]
            records = inputs.source(size)
            if name == "cifrado":
                yield Measurement(name, repetition, conditions, _encryption(records, repetition))
            elif name == "anonimizacion":
                levels, metrics = _privacy(records, conditions["k"], conditions["t"])
                yield Measurement(name, repetition, {**conditions, **levels}, metrics)
            else:
                operation = {
                    "reconstruccion": _reconstruction, "integridad_local": _local_integrity, "busqueda": _search,
                }[name]
                yield from operation(inputs.partition(size), records, conditions, repetition)

        _repetitions(run, name, conditions, config.repetitions, measure)
    if progress is not None:
        progress(len(jobs), len(jobs), "Mediciones terminadas")
    return run
