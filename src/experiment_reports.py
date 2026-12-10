"""Statistical tables, publication figures and safe experimental exports."""

import csv
import json
from collections import defaultdict
from dataclasses import asdict, dataclass
from io import BytesIO, StringIO
from math import sqrt
from zipfile import ZIP_DEFLATED, ZipFile

from src.experiments import EXPERIMENTS, ExperimentRun, Scalar, summarize


@dataclass(frozen=True)
class Plot:
    experiment: str
    filename: str
    title: str
    x: str
    x_label: str
    y_label: str
    metrics: dict[str, str]
    series: tuple[str, ...] = ()
    filters: tuple[tuple[str, Scalar], ...] = ()
    percentage: bool = False
    logarithmic: bool = False
    diagonal: bool = False


PLOTS = (
    Plot("cifrado", "cifrado_selectivo", "Cifrado AES-128-GCM", "size", "Historiales", "Tiempo (ms)",
         {"full_ms": "Completo", "selective_ms": "Selectivo"}),
    Plot("cifrado", "ahorro_cifrado", "Ahorro del cifrado selectivo", "size", "Historiales", "Ahorro (%)",
         {"savings_percent": "Ahorro"}),
    Plot("anonimizacion", "gcp_frente_k", "Pérdida de información frente a k", "k", "k", "GCP",
         {"gcp": "GCP"}, filters=(("sweep", "k"),)),
    Plot("anonimizacion", "tiempo_frente_k", "Tiempo de anonimización frente a k", "k", "k", "Tiempo (ms)",
         {"total_ms": "Anonimización"}, filters=(("sweep", "k"),)),
    Plot("anonimizacion", "clases_frente_k", "Clases de equivalencia frente a k", "k", "k", "Número de clases",
         {"classes": "Clases"}, filters=(("sweep", "k"),)),
    Plot("anonimizacion", "gcp_frente_t", "Pérdida de información frente a t", "t", "Umbral t", "GCP",
         {"gcp": "GCP"}, filters=(("sweep", "t"),)),
    Plot("anonimizacion", "distancia_frente_t", "Distancia máxima frente al umbral", "t", "Umbral t",
         "Distancia de variación total", {"max_distance": "Distancia máxima"},
         filters=(("sweep", "t"),), diagonal=True),
    Plot("anonimizacion", "clases_frente_t", "Clases de equivalencia frente a t", "t", "Umbral t",
         "Número de clases", {"classes": "Clases"}, filters=(("sweep", "t"),)),
    Plot("reconstruccion", "tiempos_reconstruccion", "Tres modalidades de reconstrucción", "size",
         "Historiales", "Tiempo (ms)", {"total_ms": ""}, series=("mode",)),
    Plot("reconstruccion", "tiempos_descifrado", "Descifrado de los historiales originales", "size",
         "Historiales", "Tiempo (ms)", {"full_decryption_ms": "Completo", "selective_decryption_ms": "Selectivo"}),
    Plot("reconstruccion", "ahorro_descifrado", "Ahorro del descifrado selectivo", "size",
         "Historiales", "Ahorro (%)", {"savings_percent": "Ahorro"}),
    Plot("integridad_local", "referencias_integridad_local", "Generación de referencias", "size",
         "Historiales", "Tiempo (ms)", {"generation_ms": ""}, series=("method",),
         filters=(("stage", "references"),)),
    Plot("integridad_local", "verificacion_integridad_local", "Verificación de integridad local", "size",
         "Historiales", "Tiempo (ms)", {"verification_ms": ""}, series=("method", "scenario")),
    Plot("integridad_local", "deteccion_integridad_local", "Cambios introducidos y detectados", "size",
         "Historiales", "Número de historiales", {"introduced": "Introducidos", "detected": "Detectados"},
         series=("method",), filters=(("scenario", "modificados"),)),
    Plot("integridad_remota", "probabilidad_integridad_remota", "Detección de bloques eliminados", "checked",
         "Bloques comprobados", "Probabilidad (%)", {"theory": "Teórica", "detection": "Experimental"},
         series=("deletion_percent",), percentage=True),
    Plot("integridad_remota", "tiempo_integridad_remota", "Tiempo por resultado del desafío", "checked",
         "Bloques comprobados", "Tiempo (ms)", {"total_ms": ""}, series=("deletion_percent", "outcome")),
    Plot("integridad_remota", "comunicacion_integridad_remota", "Volumen de comunicación del desafío", "checked",
         "Bloques comprobados", "Bytes (escala logarítmica)",
         {"communication_bytes": "Protocolo", "file_bytes": "Archivo completo"},
         series=("deletion_percent",), logarithmic=True),
    Plot("busqueda", "tiempos_busqueda", "Tiempo medio por consulta en cada repetición", "mode",
         "Modalidad", "Tiempo (ms)", {"total_ms": "Consulta"}, filters=(("query", "Media de consultas"),)),
    Plot("busqueda", "precision_busqueda", "Precisión media de las consultas de referencia", "mode",
         "Modalidad", "Precisión (%)", {"p5": "P@5", "p10": "P@10"},
         filters=(("query", "Media de consultas"),), percentage=True),
    Plot("busqueda", "construccion_indices", "Construcción de índices", "index",
         "Índice", "Tiempo (ms)", {"construction_ms": "Construcción"}),
    Plot("busqueda", "tamano_indices", "Tamaño serializado de índices", "index",
         "Índice", "Bytes", {"index_bytes": "Tamaño"}),
)


def _figure(title: str, x_label: str, y_label: str):
    from matplotlib.figure import Figure
    from matplotlib.ticker import ScalarFormatter

    figure = Figure(figsize=(8, 4.8), layout="constrained")
    axes = figure.subplots()
    axes.set(title=title, xlabel=x_label, ylabel=y_label)
    axes.yaxis.set_major_formatter(ScalarFormatter(useOffset=False))
    axes.grid(axis="y", alpha=0.25)
    axes.set_axisbelow(True)
    axes.spines[["right", "top"]].set_visible(False)
    return figure, axes


def _as_png(figure) -> bytes:
    target = BytesIO()
    figure.savefig(target, format="png", dpi=180, facecolor="white")
    return target.getvalue()


def _value(row: dict, factor: int) -> tuple[float, float]:
    if row["metric"] == "detection":
        return factor * row["mean"], factor * row["stddev"] / sqrt(row["samples"])
    return factor * row["median"], factor * row["stddev"]


def _plot(spec: Plot, summaries: list[dict[str, Scalar]]) -> bytes | None:
    groups = defaultdict(list)
    factor = 100 if spec.percentage else 1
    for row in summaries:
        if row["experiment"] != spec.experiment or row["metric"] not in spec.metrics or spec.x not in row:
            continue
        if not all(row.get(key) == value for key, value in spec.filters):
            continue
        if bool(row["outcome"]) != ("outcome" in spec.series):
            continue
        metric_label = spec.metrics[row["metric"]]
        dimensions = [
            f"{row[name]:g} % eliminados" if name == "deletion_percent" else str(row[name])
            for name in spec.series
        ]
        label = " · ".join(part for part in (metric_label, *dimensions) if part)
        groups[label].append((row[spec.x], *_value(row, factor)))
    if not groups:
        return None

    figure, axes = _figure(spec.title, spec.x_label, spec.y_label)
    if spec.x in ("mode", "index"):
        categories = tuple(dict.fromkeys(point[0] for points in groups.values() for point in points))
        width = 0.72 / len(groups)
        for offset, (label, points) in enumerate(groups.items()):
            x, values, dispersion = zip(*points)
            positions = [categories.index(name) + (offset - (len(groups) - 1) / 2) * width for name in x]
            axes.bar(positions, values, width, yerr=dispersion, capsize=3, label=label)
        axes.set_xticks(range(len(categories)), categories)
    else:
        for label, points in groups.items():
            x, values, dispersion = zip(*sorted(points))
            axes.errorbar(x, values, yerr=dispersion, marker="o", capsize=3, label=label)
        if spec.diagonal:
            x = [point[0] for points in groups.values() for point in points]
            axes.plot([0, max(x)], [0, max(x)], color="gray", linestyle="--", label="Umbral solicitado")
    if spec.logarithmic:
        axes.set_yscale("log")
    if spec.percentage:
        axes.set_ylim(bottom=0, top=max(105, axes.get_ylim()[1]))
    if len(groups) > 1 or spec.diagonal:
        axes.legend(fontsize=8, ncols=2)
    return _as_png(figure)


def _remote_agreement(summaries: list[dict[str, Scalar]]) -> bytes | None:
    scenarios = defaultdict(dict)
    for row in summaries:
        if row["experiment"] == "integridad_remota" and row["metric"] in ("theory", "detection"):
            scenarios[row["deletion_percent"], row["checked"]][row["metric"]] = _value(row, 100)
    if not scenarios:
        return None
    figure, axes = _figure("Detección observada frente a probabilidad exacta", "Teórica (%)", "Experimental (%)")
    by_deletion = defaultdict(list)
    for (percentage, _), values in scenarios.items():
        by_deletion[percentage].append((values["theory"][0], *values["detection"]))
    axes.plot([0, 100], [0, 100], linestyle="--", color="gray", label="Coincidencia exacta")
    for percentage, points in by_deletion.items():
        x, y, error = zip(*points)
        axes.errorbar(x, y, yerr=error, fmt="o", capsize=3, label=f"{percentage:g} % eliminados")
    axes.set(xlim=(-2, 102), ylim=(-2, 102))
    axes.legend(fontsize=8)
    return _as_png(figure)


def raw_rows(run: ExperimentRun) -> list[dict[str, Scalar]]:
    return [
        {"experiment": row.experiment, "repetition": row.repetition, **row.conditions,
         "outcome": row.outcome or "", **row.metrics}
        for row in run.measurements
    ]


def failure_rows(run: ExperimentRun) -> list[dict[str, Scalar]]:
    return [
        {"experiment": failure.experiment, "repetition": failure.repetition, **failure.conditions,
         "reason": failure.reason}
        for failure in run.failures
    ]


def _csv_bytes(rows: list[dict]) -> bytes:
    columns = tuple(dict.fromkeys(key for row in rows for key in row))
    output = StringIO(newline="")
    writer = csv.DictWriter(output, columns)
    if columns:
        writer.writeheader()
        writer.writerows(rows)
    return output.getvalue().encode("utf-8-sig")


def _markdown(run: ExperimentRun, summaries: list[dict[str, Scalar]]) -> bytes:
    config = run.config
    lines = [
        "# Resultados experimentales de SecureMed", "",
        f"Medición iniciada el {run.environment['started_utc']} en {run.environment['os']}, "
        f"con Python {run.environment['python']}.",
        f"Lotes de {', '.join(map(str, config.sizes))} historiales sintéticos, semilla {config.seed}, "
        f"{config.repetitions} repeticiones de rendimiento y {config.remote_repetitions} desafíos por condición.",
        "", "| Experimento | Mediciones individuales | Fallos registrados |", "|---|---:|---:|",
    ]
    for name in config.selected:
        measurements = sum(row.experiment == name for row in run.measurements)
        failures = sum(row.experiment == name for row in run.failures)
        lines.append(f"| {EXPERIMENTS[name]} | {measurements} | {failures} |")
    largest = max(config.sizes)
    lines += ["", "## Indicadores del lote mayor", "",
              "| Experimento | Condición | Indicador | Valor |", "|---|---|---|---:|"]
    for row in summaries:
        if row.get("size") != largest or row["outcome"]:
            continue
        metric = row["metric"]
        name = row["experiment"]
        if metric == "savings_percent":
            condition = row.get("mode", "AES-128-GCM")
            label, value = "Mediana de ahorro", f"{row['median']:.2f} %"
        elif metric in ("p5", "p10") and row.get("query") == "Media de consultas":
            condition = row["mode"]
            label, value = f"{metric[0].upper()}@{metric[1:]}", f"{row['mean']:.2%}"
        elif metric == "total_ms" and name == "reconstruccion":
            condition = row["mode"]
            label, value = "Mediana de acceso", f"{row['median']:.3f} ms"
        elif metric == "gcp" and name == "anonimizacion":
            condition = f"k={row['k']}, t={row['t']:g} · barrido de {row['sweep']}"
            label, value = "GCP", f"{row['median']:.4f}"
        elif metric == "detected" and row.get("scenario") == "modificados":
            condition = row["method"]
            label, value = "Mediana de cambios detectados", f"{row['median']:g}"
        elif metric == "detection" and name == "integridad_remota":
            condition = f"{row['checked']} comprobados, {row['deleted']} ausentes"
            label, value = "Detección observada", f"{row['mean']:.2%}"
        else:
            continue
        lines.append(f"| {EXPERIMENTS[name]} | {condition} | {label} | {value} |")
    lines += [
        "", "## Interpretación", "",
        "- Las figuras temporales muestran medianas y desviaciones estándar muestrales. "
        "La frecuencia experimental de pérdidas utiliza medias de resultados binarios y error estándar.",
        "- La anonimización usa generalizaciones globales y diagnósticos categóricos para aproximar t-closeness.",
        "- SHA-256 con XOR requiere referencias fiables. HMAC aporta autenticación con una clave compartida.",
        "- La integridad remota usa RSA de 512 bits con finalidad didáctica. "
        "La probabilidad mide selección de bloques ausentes en el modelo simulado.",
        "- La búsqueda usa relevancia objetiva sobre datos sintéticos. Los tokens deterministas y los tamaños "
        "de listas revelan patrones de consulta.",
        "", "Los CSV de cada experimento contienen las mediciones y sus agregados. "
        "La configuración JSON incluye las versiones, el procesador y la memoria cuando están disponibles.",
    ]
    return ("\n".join(lines) + "\n").encode("utf-8")


def build_artifacts(run: ExperimentRun) -> dict[str, bytes]:
    individual = raw_rows(run)
    statistics = summarize(run.measurements)
    artifacts = {
        "mediciones_individuales.csv": _csv_bytes(individual),
        "estadisticas_agregadas.csv": _csv_bytes(statistics),
        "configuracion_experimental.json": json.dumps(
            {"config": asdict(run.config), "environment": run.environment}, ensure_ascii=False, indent=2
        ).encode("utf-8"),
        "resumen_experimental.md": _markdown(run, statistics),
    }
    if run.failures:
        artifacts["fallos_experimentales.csv"] = _csv_bytes(failure_rows(run))
    for name in run.config.selected:
        for label, rows in (("mediciones", individual), ("estadisticas", statistics)):
            filtered = [row for row in rows if row["experiment"] == name]
            if filtered:
                artifacts[f"{name}/{name}_{label}.csv"] = _csv_bytes(filtered)
    for spec in PLOTS:
        png = _plot(spec, statistics)
        if png is not None:
            artifacts[f"{spec.experiment}/{spec.filename}.png"] = png
    png = _remote_agreement(statistics)
    if png is not None:
        artifacts["integridad_remota/teorica_frente_experimental.png"] = png
    return artifacts


def archive(artifacts: dict[str, bytes]) -> bytes:
    target = BytesIO()
    with ZipFile(target, "w", compression=ZIP_DEFLATED) as output:
        for path, content in artifacts.items():
            output.writestr(path, content)
    return target.getvalue()
