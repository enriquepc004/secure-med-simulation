"""Medical record examples and attribute classification."""

import streamlit as st

from views.components import (
    render_process_flow,
    render_section_heading,
    render_stage_heading,
    render_placeholder,
)

MISSION = {
    "title": "Historiales médicos",
    "description": "Identifica EID, QID e información médica (MI) en datos ficticios.",
}


def render() -> None:
    render_stage_heading(MISSION)
    render_section_heading("Datos de entrada", "Tabla ficticia de ejemplo; no corresponde a personas reales.")
    st.table(
        [
            {"EID": "ID-EJEMPLO-01", "Edad (QID)": "60–69", "Región (QID)": "Zona A", "MI": "Categoría A"},
            {"EID": "ID-EJEMPLO-02", "Edad (QID)": "40–49", "Región (QID)": "Zona B", "MI": "Categoría B"},
        ]
    )

    render_section_heading("Proceso")
    render_process_flow(("Tabla original T", "Clasificación de atributos", "EID · QID · MI"))

    controls, output = st.columns([1, 2])
    with controls:
        render_section_heading("Controles")
        st.button(
            "Generar historiales de ejemplo",
            key="generate_records",
            disabled=True,
            use_container_width=True,
        )
        st.caption("Generación pendiente de implementación.")
    with output:
        render_section_heading("Resultados")
        render_placeholder(
            "Clasificación",
            "Los registros de ejemplo no se procesan automáticamente.",
        )