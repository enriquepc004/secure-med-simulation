"""Streamlit controls and results for vertical partitioning."""

import pandas as pd
import streamlit as st

from src.partition import TABLE_COLUMNS, PartitionResult, partition_records
from views.components import (
    render_placeholder,
    render_process_flow,
    render_section_heading,
    render_stage_heading,
)
from views.data_generation import DATASET_STATE_KEY, PREVIEW_ROWS

MISSION = {
    "title": "Partición vertical",
    "description": "Separa T en información médica, cuasi-identificadores anonimizados y datos cifrados.",
}

TABLE_DESCRIPTIONS = {
    "Tp": "Información médica en claro para análisis.",
    "Ta": "Cuasi-identificadores generalizados para reducir la reidentificación.",
    "Te": "Identificadores y cuasi-identificadores originales protegidos con AES-GCM.",
}


def _render_results(result: PartitionResult) -> None:
    privacy = result.anonymization
    render_section_heading("Resultados")
    st.success(f"k-anonimato (k = {privacy.k}) y t-closeness (t = {privacy.t:g}) cumplidos.")
    metrics = st.columns(4)
    metrics[0].metric("Clases de equivalencia", privacy.class_count)
    metrics[1].metric("Clase más pequeña", privacy.smallest_class)
    metrics[2].metric("Distancia máxima", f"{privacy.max_distance:.6f}")
    metrics[3].metric("Pérdida de información (GCP)", f"{privacy.gcp:.2%}")
    st.caption(f"Hasta {PREVIEW_ROWS} filas por tabla. Los CSV contienen el lote completo.")
    for column, (name, fields) in zip(st.columns(3), TABLE_COLUMNS.items()):
        with column:
            render_section_heading(name, TABLE_DESCRIPTIONS[name])
            st.caption(", ".join(fields))
            st.dataframe(
                pd.DataFrame.from_records(result.cloud.tables[name][:PREVIEW_ROWS], columns=fields),
                hide_index=True,
            )
            st.caption(f"Tamaño del CSV: {len(result.csv_exports[name]):,} bytes")
            st.download_button(
                f"Descargar {name}",
                data=result.csv_exports[name],
                file_name=f"{name}.csv",
                mime="text/csv",
                key=f"download_partition_{name}",
            )

    render_section_heading("Tiempos de ejecución", "Mediciones de esta ejecución en memoria.")
    timings = result.timings
    measurements = (
        ("Generación de claves y envoltura", timings.keys),
        ("Cifrado selectivo (8 atributos)", timings.selective_encryption),
        ("Cifrado completo (12 atributos)", timings.full_encryption),
        ("Anonimización", timings.anonymization),
        ("Preparación del almacenamiento y de los CSV", timings.storage_preparation),
        ("Partición vertical completa", timings.total),
    )
    st.table([
        {"Operación": name, "Tiempo (ms)": f"{seconds * 1000:.3f}"}
        for name, seconds in measurements
    ])
    savings = timings.encryption_savings_percent
    if savings is not None:
        st.caption(f"Ahorro del cifrado selectivo: {savings:.2f} % respecto al cifrado completo.")
    st.caption("El total de la partición excluye la medición comparativa de cifrado completo.")


def render() -> None:
    render_stage_heading(MISSION)
    render_section_heading("Datos de entrada")
    batch = st.session_state.get(DATASET_STATE_KEY)
    records = batch["records"] if batch else []
    st.caption(f"Historiales disponibles: {len(records)}")
    if records:
        st.caption("Cuasi-identificadores originales")
        st.dataframe(
            pd.DataFrame.from_records(records[:PREVIEW_ROWS], columns=TABLE_COLUMNS["Ta"]),
            hide_index=True,
        )
    else:
        render_placeholder("Vista previa", "Genera un lote en la misión Historiales médicos.")

    controls, process = st.columns([1, 2])
    with controls:
        render_section_heading("Controles")
        k = st.number_input(
            "k — tamaño mínimo de clase",
            min_value=1,
            max_value=max(1, len(records)),
            value=min(2, max(1, len(records))),
            step=1,
            key="partition_k",
            disabled=not records,
        )
        t = st.number_input(
            "t — distancia máxima",
            min_value=0.0,
            max_value=1.0,
            value=0.2,
            step=0.01,
            key="partition_t",
            disabled=not records,
        )
        execute = st.button(
            "Ejecutar partición",
            key="execute_partition",
            disabled=not records,
            use_container_width=True,
        )
    with process:
        render_section_heading("Proceso")
        render_process_flow(("Tabla original T", "Partición vertical", "Tp · Ta · Te"))

    if execute:
        batch["derived_results"] = {}
        try:
            with st.spinner("Calculando particiones…"):
                result = partition_records(records, k, t)
        except ValueError as error:
            st.error(str(error))
        else:
            batch["derived_results"]["partition"] = result

    result = batch["derived_results"].get("partition") if batch else None
    if result is None:
        render_section_heading("Resultados")
        for column, (name, description) in zip(st.columns(3), TABLE_DESCRIPTIONS.items()):
            with column:
                render_placeholder(name, description)
    else:
        _render_results(result)
