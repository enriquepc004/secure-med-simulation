"""Synthetic record generation and attribute classification."""

import pandas as pd
import streamlit as st

from src.dataset import (
    ATTRIBUTE_GROUPS,
    MAX_RECORDS,
    MAX_SEED,
    RECORD_COLUMNS,
    generate_records,
)
from views.components import (
    render_placeholder,
    render_process_flow,
    render_section_heading,
    render_stage_heading,
)

MISSION = {
    "title": "Historiales médicos",
    "description": "Identifica EID, QID e información médica (MI) en datos ficticios.",
}

DATASET_STATE_KEY = "medical_dataset"
PREVIEW_ROWS = 10


def _generate_dataset() -> None:
    seed = st.session_state["dataset_seed"]
    records = generate_records(st.session_state["dataset_count"], seed)
    # Each mission can store its batch-dependent outputs under derived_results.
    st.session_state[DATASET_STATE_KEY] = {
        "records": records,
        "seed": seed,
        "derived_results": {},
    }


def render() -> None:
    render_stage_heading(MISSION)
    render_section_heading("Datos de entrada", "Historiales completamente ficticios.")
    batch = st.session_state.get(DATASET_STATE_KEY)
    if batch is None:
        render_placeholder("Vista previa", "Genera un lote para ver los historiales.")
    else:
        table = pd.DataFrame.from_records(batch["records"], columns=RECORD_COLUMNS)
        st.caption(
            f"Muestra de {min(PREVIEW_ROWS, len(table))} de {len(table)} historiales. "
            f"Semilla del lote: {batch['seed']}."
        )
        st.dataframe(table.head(PREVIEW_ROWS), hide_index=True)

    render_section_heading("Proceso")
    render_process_flow(("Tabla original T", "Clasificación de atributos", "EID · QID · MI"))

    controls, output = st.columns([1, 2])
    with controls:
        render_section_heading("Controles")
        st.number_input(
            "Número de historiales",
            min_value=1,
            max_value=MAX_RECORDS,
            value=len(batch["records"]) if batch else 20,
            step=1,
            key="dataset_count",
        )
        st.number_input(
            "Semilla",
            min_value=0,
            max_value=MAX_SEED,
            value=batch["seed"] if batch else 42,
            step=1,
            key="dataset_seed",
        )
        st.button(
            "Generar historiales de ejemplo",
            key="generate_records",
            on_click=_generate_dataset,
            use_container_width=True,
        )
        if batch is not None:
            st.download_button(
                "Descargar CSV",
                data=table.to_csv(index=False).encode("utf-8-sig"),
                file_name="historiales_sinteticos.csv",
                mime="text/csv",
                key="download_records",
            )
    with output:
        render_section_heading("Resultados", "Clasificación de los atributos")
        st.table(
            [
                {"Grupo": group, "Atributos": ", ".join(fields)}
                for group, fields in ATTRIBUTE_GROUPS.items()
            ]
        )
