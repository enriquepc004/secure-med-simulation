"""Command-line entry point for the same evaluation used by Streamlit."""

import argparse
import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from src.experiment_reports import archive, build_artifacts
from src.experiments import EXPERIMENTS, ExperimentConfig, preset, run_experiments


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ejecutar la evaluación experimental de SecureMed.")
    parser.add_argument("--preset", choices=("rapida", "completa"), default="rapida")
    parser.add_argument("--config", type=Path, help="JSON de parámetros o configuración exportada.")
    parser.add_argument("--experiments", nargs="+", choices=tuple(EXPERIMENTS))
    parser.add_argument("--output", type=Path, required=True, help="Directorio de salida.")
    args = parser.parse_args(argv)
    parameters = asdict(preset(args.preset))
    try:
        if args.config:
            overrides = json.loads(args.config.read_text(encoding="utf-8-sig"))
            parameters.update(overrides.get("config", overrides))
        if args.experiments:
            parameters["selected"] = args.experiments
        config = ExperimentConfig.from_mapping(parameters)
    except (AttributeError, OSError, TypeError, ValueError) as error:
        parser.error(str(error))

    def show_progress(done: int, total: int, label: str) -> None:
        print(f"[{done}/{total}] {label}", flush=True)

    run = run_experiments(config, show_progress)
    artifacts = build_artifacts(run)
    target = args.output
    if target.is_dir() and any(target.iterdir()):
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        target /= stamp
    target.mkdir(parents=True, exist_ok=True)
    for name, content in artifacts.items():
        file = target / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(content)
    (target / "resultados_securemed.zip").write_bytes(archive(artifacts))
    print(f"{len(run.measurements)} mediciones, {len(run.failures)} fallos. Archivos en {target.resolve()}")
    return int(bool(run.failures) or not run.measurements)


if __name__ == "__main__":
    raise SystemExit(main())
