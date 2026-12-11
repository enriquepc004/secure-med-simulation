"""Configure and inspect the standalone experimental evaluation in Streamlit."""

import pandas as pd
import streamlit as st

from src.experiment_reports import archive, build_artifacts, failure_rows
from src.experiments import EXPERIMENTS, ExperimentConfig, ExperimentRun, preset, run_experiments, summarize
from views.components import render_placeholder, render_section_heading, render_stage_heading
from views.data_generation import DATASET_STATE_KEY


MISSION = {
    "title": "Resultados experimentales",
    "description": "Mide el rendimiento y la calidad de las seis misiones sobre lotes sintéticos reproducibles.",
}
STATE_KEY = "experimental_results"
PRESETS = {"completa": "Completa", "rapida": "Rápida"}
NOTES = {
    "cifrado": "El tiempo corresponde al cifrado celda a celda. Los bytes cifrados se miden en Base64.",
    "anonimizacion": "Cada barrido cambia un único umbral. El algoritmo busca generalizaciones globales y usa diagnósticos categóricos.",
    "reconstruccion": "Los tiempos de verificación del original y del descifrado de referencia se registran aparte del acceso.",
    "integridad_local": "Las mismas filas y diagnósticos cambian para ambos mecanismos. HMAC aporta autenticación con una clave compartida.",
    "integridad_remota": "Las frecuencias se refieren a los bloques ausentes. El protocolo usa un módulo RSA didáctico de 512 bits.",
    "busqueda": "Los índices de referencia y los híbridos usan las mismas consultas. Los criterios de relevancia se fijan en el lote antes de medir.",
}


def _list_input(preset_name: str, key: str, label: str, values: tuple) -> str:
    return st.text_input(label, " ".join(map(str, values)), key=f"experiment_{preset_name}_{key}")


def _parse_list(text: str, cast, label: str) -> tuple:
    try:
        return tuple(cast(value.replace(",", ".") if cast is float else value) for value in text.split())
    except ValueError:
        raise ValueError(f"{label} requiere números separados por espacios.") from None


def _configuration() -> ExperimentConfig | None:
    preset_name = st.selectbox("Configuración inicial", tuple(PRESETS), format_func=PRESETS.__getitem__,
                               key="experiment_preset")
    defaults = preset(preset_name)
    with st.form(f"experiment_form_{preset_name}"):
        selected = st.multiselect(
            "Experimentos", tuple(EXPERIMENTS), default=defaults.selected, format_func=EXPERIMENTS.__getitem__,
            key=f"experiment_{preset_name}_selected",
        )
        left, right = st.columns(2)
        with left:
            sizes = _list_input(preset_name, "sizes", "Tamaños de lote", defaults.sizes)
            seed = st.number_input("Semilla", min_value=0, value=defaults.seed, step=1,
                                   key=f"experiment_{preset_name}_seed")
            repetitions = st.number_input("Repeticiones de rendimiento", min_value=1,
                                          value=defaults.repetitions, step=1,
                                          key=f"experiment_{preset_name}_repetitions")
        with right:
            reference_k = st.number_input("k de referencia", min_value=1, value=defaults.reference_k,
                                          step=1, key=f"experiment_{preset_name}_reference_k")
            reference_t = st.number_input("t de referencia", min_value=0.0, max_value=1.0,
                                          value=defaults.reference_t, step=0.01,
                                          key=f"experiment_{preset_name}_reference_t")
            st.caption("El lote mayor se utiliza para los barridos, la integridad remota y la búsqueda.")
        with st.expander("Barridos de anonimización"):
            k_values = _list_input(preset_name, "k", "Valores de k", defaults.k_values)
            t_values = _list_input(preset_name, "t", "Valores de t", defaults.t_values)
        with st.expander("Integridad remota"):
            challenge_sizes = _list_input(preset_name, "challenge", "Bloques por desafío", defaults.challenge_sizes)
            percentages = _list_input(preset_name, "percentages", "Porcentajes eliminados", defaults.deletion_percentages)
            remote_repetitions = st.number_input(
                "Desafíos por condición", min_value=1, value=defaults.remote_repetitions, step=1,
                key=f"experiment_{preset_name}_remote_repetitions",
            )
            table = st.selectbox("Tabla almacenada", ("Tp", "Ta", "Te"), key=f"experiment_{preset_name}_table")
            block_size = st.number_input(
                "Tamaño del bloque en bytes", min_value=1, value=defaults.block_size, step=1,
                key=f"experiment_{preset_name}_block_size",
            )
        st.caption("Separa los valores de cada lista con espacios.")
        submitted = st.form_submit_button("Ejecutar evaluación", key="experiment_execute")
    if not submitted:
        return None
    try:
        return ExperimentConfig(
            sizes=_parse_list(sizes, int, "Tamaños de lote"), seed=seed, repetitions=repetitions,
            k_values=_parse_list(k_values, int, "Valores de k") if "anonimizacion" in selected else defaults.k_values,
            t_values=_parse_list(t_values, float, "Valores de t") if "anonimizacion" in selected else defaults.t_values,
            reference_k=reference_k, reference_t=reference_t,
            challenge_sizes=(_parse_list(challenge_sizes, int, "Bloques por desafío")
                             if "integridad_remota" in selected else defaults.challenge_sizes),
            deletion_percentages=(_parse_list(percentages, float, "Porcentajes eliminados")
                                  if "integridad_remota" in selected else defaults.deletion_percentages),
            remote_repetitions=remote_repetitions, remote_table=table, block_size=block_size,
            selected=tuple(selected),
        )
    except ValueError as error:
        st.error(str(error))
        return None


def _demo_measurements(batch: dict) -> list[dict]:
    derived = batch["derived_results"]
    rows = []

    def timing(mission: str, label: str, seconds: float) -> None:
        rows.append({"Misión": mission, "Medición": label, "Tiempo (ms)": round(1000 * seconds, 3)})

    partition = derived.get("partition")
    if partition is not None:
        timing("Partición", "Cifrado selectivo", partition.timings.selective_encryption)
        timing("Partición", "Cifrado completo", partition.timings.full_encryption)
        timing("Partición", "Anonimización", partition.timings.anonymization)
    for mode, phases in derived.get("reconstruction_timings", {}).items():
        timing("Reconstrucción", mode, phases["total"])
    integrity = derived.get("local_integrity")
    if integrity is not None:
        for method, reference in integrity.references.items():
            timing("Integridad local", f"{method} · referencias", reference.seconds)
        for method, report in integrity.reports.items():
            timing("Integridad local", f"{method} · verificación", report.seconds)
    remote = derived.get("remote_integrity")
    if remote is not None:
        timing("Integridad remota", "TagGen", remote.tag_seconds)
        if remote.last_result is not None:
            timing("Integridad remota", "Último desafío", remote.last_result.total_seconds)
    search = derived.get("hybrid_search", {})
    evaluation = search.get("evaluation", ())
    for mode in sorted({item.mode for item in evaluation}):
        samples = [item.timings["total"] for item in evaluation if item.mode == mode]
        timing("Búsqueda", f"{mode} · media de consultas de una evaluación", sum(samples) / len(samples))
    return rows


def _downloads(artifacts: dict[str, bytes], zipped: bytes) -> None:
    st.download_button("Descargar evaluación en ZIP", zipped, "resultados_securemed.zip", "application/zip",
                       key="experiment_download_zip")
    files = (
        ("Mediciones CSV", "mediciones_individuales.csv", "text/csv"),
        ("Estadísticas CSV", "estadisticas_agregadas.csv", "text/csv"),
        ("Configuración JSON", "configuracion_experimental.json", "application/json"),
        ("Resumen Markdown", "resumen_experimental.md", "text/markdown"),
    )
    for column, (label, filename, mime) in zip(st.columns(len(files)), files):
        column.download_button(label, artifacts[filename], filename, mime, key=f"experiment_{filename}")


def _show_section(name: str, summary: list[dict], artifacts: dict[str, bytes]) -> None:
    rows = [row for row in summary if row["experiment"] == name]
    if not rows:
        render_placeholder(EXPERIMENTS[name], "No hay mediciones válidas de este experimento en la evaluación.")
        return
    st.caption(NOTES[name])
    figures = tuple(path for path in artifacts if path.startswith(f"{name}/") and path.endswith(".png"))
    if figures:
        figure = st.selectbox("Figura", figures, key=f"experimental_figure_{name}",
                              format_func=lambda path: path.split("/")[-1].removesuffix(".png").replace("_", " ").capitalize())
        st.image(artifacts[figure])
        st.download_button("Descargar figura PNG", artifacts[figure], figure.split("/")[-1], "image/png",
                           key=f"experimental_figure_download_{name}")
    metrics = tuple(dict.fromkeys(row["metric"] for row in rows))
    metric = st.selectbox("Indicador de la tabla", metrics, key=f"experimental_metric_{name}")
    table = pd.DataFrame([row for row in rows if row["metric"] == metric]).drop(columns=["experiment", "metric"])
    if set(table["outcome"]) == {""}:
        table = table.drop(columns=["outcome"])
    st.dataframe(table.dropna(axis=1, how="all"), hide_index=True)


def _show_run(run: ExperimentRun, artifacts: dict[str, bytes], zipped: bytes) -> None:
    summary = summarize(run.measurements)
    tabs = st.tabs(("Resumen general", *EXPERIMENTS.values()))
    with tabs[0]:
        render_section_heading("Última evaluación")
        st.caption(f"{run.environment['started_utc']} · semilla {run.config.seed}")
        values = st.columns(3)
        values[0].metric("Mediciones", len(run.measurements))
        values[1].metric("Fallos registrados", len(run.failures))
        values[2].metric("Experimentos con datos", len({row.experiment for row in run.measurements}))
        if run.failures:
            st.warning("Hay configuraciones o repeticiones fallidas. Las demás mediciones siguen disponibles.")
            st.dataframe(failure_rows(run), hide_index=True)
        with st.expander("Entorno experimental"):
            st.json(run.environment)
        _downloads(artifacts, zipped)
    for name, tab in zip(EXPERIMENTS, tabs[1:]):
        with tab:
            _show_section(name, summary, artifacts)


def render() -> None:
    render_stage_heading(MISSION, "Evaluación separada de las demostraciones individuales.")
    render_section_heading("Configurar evaluación")
    config = _configuration()
    if config is not None:
        bar = st.progress(0, text="Preparando la evaluación")

        def show_progress(done: int, total: int, label: str) -> None:
            bar.progress(done / total, text=label)

        run = run_experiments(config, show_progress)
        with st.spinner("Generando tablas, figuras y archivos de descarga…"):
            artifacts = build_artifacts(run)
            st.session_state[STATE_KEY] = (run, artifacts, archive(artifacts))

    batch = st.session_state.get(DATASET_STATE_KEY)
    with st.expander("Mediciones individuales de las otras misiones"):
        manual = _demo_measurements(batch) if batch else []
        if manual:
            st.caption(f"Lote activo de {len(batch['records'])} historiales con semilla {batch['seed']}.")
            st.dataframe(manual, hide_index=True)
        else:
            st.info("Las mediciones aparecerán después de ejecutar alguna de las misiones.")
    current = st.session_state.get(STATE_KEY)
    if current is None:
        render_placeholder("Evaluación experimental", "Selecciona los experimentos y ejecuta una evaluación.")
    else:
        _show_run(*current)
