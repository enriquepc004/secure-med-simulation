"""Streamlit workflow for the simulated owner and provider."""

import pandas as pd
import streamlit as st

from src.partition import TABLE_COLUMNS
from src.remote_integrity import (
    MODULUS_BITS,
    RemoteDemo,
    RemoteScope,
    detection_probability,
    execute_challenge,
    prepare_remote,
    run_experiments,
)
from views.components import (
    render_placeholder,
    render_process_flow,
    render_section_heading,
    render_stage_heading,
)
from views.data_generation import DATASET_STATE_KEY


MISSION = {
    "title": "Integridad remota",
    "description": "Comprueba una muestra de los bloques del proveedor sin descargar el archivo completo.",
}
PHASES = ("Preparación (Setup)", "Etiquetas (TagGen)", "Desafío (Challenge)",
          "Generar prueba (GenProof)", "Verificar prueba (CheckProof)")


def _show_file(demo: RemoteDemo) -> None:
    total = len(demo.owner.tags)
    st.caption(
        f"{total:,} bloques · Archivo de {demo.file_size:,} bytes · "
        f"Etiquetas de {demo.owner.tag_bytes:,} bytes"
    )
    st.caption(
        f"Eliminados: {demo.deleted_count} ({demo.deleted_count / total:.1%}). "
        f"Alterados: {demo.altered_count}."
    )
    st.table([
        {"Preparación inicial": "Setup", "Tiempo (ms)": f"{demo.setup_seconds * 1000:.3f}"},
        {"Preparación inicial": "TagGen", "Tiempo (ms)": f"{demo.tag_seconds * 1000:.3f}"},
    ])


def _restore(demo: RemoteDemo) -> None:
    demo.simulate(0, 0)
    st.session_state["remote_deleted"] = 0
    st.session_state["remote_altered"] = 0


def _challenge_controls(demo: RemoteDemo) -> int:
    total = len(demo.owner.tags)
    deleted = st.number_input(
        "Número de bloques eliminados", min_value=0, max_value=total,
        value=demo.deleted_count, step=1, key="remote_deleted",
    )
    altered = st.number_input(
        "Número de bloques alterados", min_value=0, max_value=total,
        value=demo.altered_count, step=1, key="remote_altered",
    )
    if deleted + altered > total:
        st.warning("La suma de bloques eliminados y alterados excede el total.")
    edit, restore = st.columns(2)
    if edit.button(
        "Aplicar cambios", key="remote_apply", disabled=deleted + altered > total,
    ):
        demo.simulate(deleted, altered)
    restore.button("Restaurar bloques", key="remote_restore", on_click=_restore, args=(demo,))

    count = st.number_input(
        "Bloques comprobados por desafío", min_value=1, max_value=total,
        value=min(5, total), step=1, key="remote_checked", on_change=demo.clear_results,
    )
    if st.button("Ejecutar comprobación", key="remote_execute", use_container_width=True):
        demo.last_result = execute_challenge(demo.owner, demo.provider_blocks, count)
    repetitions = st.number_input(
        "Repeticiones por tamaño", min_value=1, max_value=200, value=20, step=1,
        key="remote_repetitions", on_change=demo.experiments.clear,
    )
    sizes = sorted({max(1, count // 2), count, min(total, count * 2)})
    st.caption(f"Tamaños del desafío para la serie: {', '.join(map(str, sizes))}.")
    if st.button("Ejecutar desafíos repetidos", key="remote_experiment", use_container_width=True):
        with st.spinner("Ejecutando desafíos independientes…"):
            demo.experiments[:] = run_experiments(demo.owner, demo.provider_blocks, sizes, repetitions)
    return count


def _show_probability(demo: RemoteDemo, count: int) -> None:
    probability = detection_probability(len(demo.owner.tags), demo.deleted_count, count)
    st.metric("Probabilidad de seleccionar algún bloque eliminado", f"{probability.exact:.2%}")
    if probability.lower is not None:
        st.caption(
            f"Cota inferior del artículo: {probability.lower:.2%}. "
            f"Cota superior corregida: {probability.upper:.2%}."
        )
    st.caption("El cálculo depende de las eliminaciones aplicadas y del tamaño del desafío.")


def _show_challenge(demo: RemoteDemo, count: int) -> None:
    result = demo.last_result
    if result is None or len(result.indices) != count:
        render_placeholder("Desafío", "Ejecuta una comprobación para ver la prueba.")
        return
    if result.accepted:
        st.success("Prueba aceptada para los bloques seleccionados.")
        if demo.deleted_count:
            st.caption("El desafío no seleccionó bloques eliminados. Otros bloques pueden faltar.")
    elif result.proof.value is None:
        st.error("Prueba rechazada. Falta al menos un bloque solicitado.")
    else:
        st.error("Prueba rechazada. La respuesta no coincide con la prueba esperada.")

    with st.expander("Índices seleccionados y pruebas"):
        st.text(", ".join(map(str, result.indices)))
        st.caption("Respuesta R del proveedor")
        st.code(
            hex(result.proof.value) if result.proof.value is not None else "Sin prueba",
            language=None,
        )
        st.caption("Valor esperado R′ por el propietario")
        st.code(hex(result.expected), language=None)

    st.table([
        {"Fase": label, "Tiempo (ms)": f"{seconds * 1000:.3f}"}
        for label, seconds in (
            ("Challenge", result.challenge_seconds),
            ("GenProof", result.proof_seconds),
            ("CheckProof", result.check_seconds),
            ("Total", result.total_seconds),
        )
    ])
    st.caption(
        f"Desafío de {result.challenge_bytes} bytes + respuesta de {result.response_bytes} bytes "
        f"= {result.communication_bytes} bytes, frente a {demo.file_size:,} bytes del archivo."
    )
    st.caption("Son tamaños de mensajes serializados en memoria. La simulación se ejecuta localmente.")


def _show_experiments(demo: RemoteDemo) -> None:
    if not demo.experiments:
        return
    render_section_heading("Desafíos repetidos")
    st.table([
        {
            "Bloques comprobados": point.count,
            "Repeticiones": point.repetitions,
            "Aceptadas": point.accepted,
            "Rechazadas": point.failed,
            "Fallos por bloques ausentes": point.deleted_hits,
            "Rechazadas con prueba": point.failed - point.deleted_hits,
            "Frecuencia de detección": f"{point.observed_detection:.2%}",
            "Probabilidad exacta": f"{point.theory:.2%}",
            "Diferencia (pp)": f"{100 * point.difference:+.2f}",
            "Tiempo medio (ms)": f"{point.mean_seconds * 1000:.3f}",
            "Comunicación media (bytes)": f"{point.mean_communication_bytes:.1f}",
        }
        for point in demo.experiments
    ])
    chart = pd.DataFrame([
        {"Bloques comprobados": point.count, "Teórica (%)": point.theory * 100,
         "Experimental (%)": point.observed_detection * 100}
        for point in demo.experiments
    ])
    st.line_chart(chart, x="Bloques comprobados", y=["Teórica (%)", "Experimental (%)"])
    if demo.altered_count:
        st.caption("La frecuencia del gráfico cuenta fallos por bloques ausentes. Los rechazos incluyen alteraciones.")


def render() -> None:
    render_stage_heading(
        MISSION, f"Propietario y proveedor simulados. Módulo RSA didáctico de {MODULUS_BITS} bits.",
    )
    batch = st.session_state.get(DATASET_STATE_KEY)
    derived = batch["derived_results"] if batch else {}
    partition = derived.get("partition")
    partition_id = getattr(partition.cloud, "partition_id", None) if partition is not None else None
    demo = derived.get("remote_integrity")
    if demo is not None and demo.scope.partition_id == partition_id:
        st.session_state.setdefault("remote_table", demo.scope.table)
        st.session_state.setdefault("remote_block_size", demo.scope.block_size)

    inputs, controls = st.columns(2)
    with controls:
        render_section_heading("Controles")
        table = st.selectbox("Tabla almacenada", tuple(TABLE_COLUMNS), key="remote_table")
        block_size = st.number_input(
            "Tamaño del bloque en bytes", min_value=128, max_value=16_384, value=1024, step=128,
            key="remote_block_size",
        )
        scope = RemoteScope(partition_id, table, block_size) if partition_id else None
        if demo is not None and demo.scope != scope:
            derived.pop("remote_integrity")
            demo = None
        if st.button("Preparar almacenamiento y etiquetas", key="remote_prepare", disabled=scope is None):
            derived.pop("remote_integrity", None)
            with st.spinner("Generando parámetros y etiquetas…"):
                demo = prepare_remote(scope, partition.csv_exports[table])
            derived["remote_integrity"] = demo
        count = _challenge_controls(demo) if demo is not None else None

    with inputs:
        render_section_heading("Datos de entrada")
        if scope is None:
            render_placeholder("Bloques de la nube", "Ejecuta la partición vertical para continuar.")
        elif demo is None:
            size = len(partition.csv_exports[table])
            total = (size + block_size - 1) // block_size
            st.caption(f"Archivo {table} de {size:,} bytes. Se dividirá en {total:,} bloques.")
            render_placeholder("Bloques de la nube", "Prepara el almacenamiento y las etiquetas.")
        else:
            _show_file(demo)

    render_section_heading("Proceso")
    render_process_flow(PHASES)
    render_section_heading("Resultados")
    if demo is None:
        render_placeholder("Prueba de integridad", "Prepara el archivo para ejecutar desafíos.")
    else:
        _show_probability(demo, count)
        _show_challenge(demo, count)
        _show_experiments(demo)
