"""Hybrid search interface."""

import streamlit as st

from views.components import (
    render_placeholder,
    render_process_flow,
    render_section_heading,
    render_stage_heading,
)

MISSION = {
    "title": "Búsqueda híbrida",
    "description": "Combina una búsqueda sobre datos cifrados con otra sobre datos en claro.",
}


def render() -> None:
    render_stage_heading(MISSION)
    encrypted_column, clear_column = st.columns(2)
    with encrypted_column:
        render_section_heading("Datos de entrada · cifrados")
        st.text_input(
            "Término para la búsqueda cifrada",
            disabled=True,
            placeholder="Pendiente de implementación",
        )
    with clear_column:
        render_section_heading("Datos de entrada · en claro")
        st.text_input(
            "Término para la búsqueda en claro",
            disabled=True,
            placeholder="Pendiente de implementación",
        )

    render_section_heading("Controles")
    st.button("Ejecutar búsqueda", disabled=True, use_container_width=True)
    render_section_heading("Proceso")
    render_process_flow(
        ("Búsqueda cifrada y en claro", "Combinar coincidencias", "Ordenar por relevancia")
    )
    render_section_heading("Resultados")
    result_columns = st.columns(3)
    with result_columns[0]:
        render_placeholder("Coincidencias cifradas", "Sin consulta.")
    with result_columns[1]:
        render_placeholder("Coincidencias en claro", "Sin consulta.")
    with result_columns[2]:
        render_placeholder("Clasificación final", "Sin resultados combinados.")