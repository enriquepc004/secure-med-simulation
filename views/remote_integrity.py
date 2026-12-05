"""Remote integrity protocol interface."""

import streamlit as st

from views.components import (
    render_placeholder,
    render_process_flow,
    render_section_heading,
    render_stage_heading,
)

MISSION = {
    "title": "Integridad remota",
    "description": "Configura visualmente una comprobación de bloques almacenados en la nube.",
}

PHASES = (
    "Preparación (Setup)",
    "Etiquetas (TagGen)",
    "Desafío (Challenge)",
    "Generar prueba (GenProof)",
    "Verificar prueba (CheckProof)",
)


def render() -> None:
    render_stage_heading(MISSION)
    input_column, control_column = st.columns([1, 1])
    with input_column:
        render_section_heading("Datos de entrada")
        render_placeholder(
            "Bloques de la nube",
            "El conjunto de bloques aún no está implementado.",
        )
    with control_column:
        render_section_heading("Controles ilustrativos")
        deleted_blocks = st.slider(
            "Número de bloques eliminados", 0, 20, 0, key="remote_deleted"
        )
        checked_blocks = st.slider(
            "Número de bloques comprobados", 0, 20, 0, key="remote_checked"
        )
        st.caption(
            f"Parámetros seleccionados: {deleted_blocks} eliminados y "
            f"{checked_blocks} comprobados; no se ejecuta ninguna prueba."
        )

    render_section_heading("Proceso")
    render_process_flow(PHASES)
    st.button("Ejecutar comprobación", disabled=True, use_container_width=True)
    render_section_heading("Resultados")
    render_placeholder(
        "Prueba de integridad",
        "No se han generado pruebas ni resultados de verificación.",
    )