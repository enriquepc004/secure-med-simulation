"""Experimental results stage, reserved for future measurements."""

import streamlit as st

from views.components import (
    render_placeholder,
    render_process_flow,
    render_section_heading,
    render_stage_heading,
)

MISSION = {
    "title": "Resultados",
    "description": "Reúne tiempos de ejecución, pruebas y comparaciones cuando estén disponibles.",
}


def render() -> None:
    render_stage_heading(MISSION)
    render_section_heading("Datos de entrada", "No hay mediciones cargadas.")
    st.button("Cargar resultados experimentales", disabled=True, use_container_width=True)

    render_section_heading("Proceso")
    render_process_flow(("Medición", "Comparación", "Interpretación"))
    render_section_heading("Resultados")
    st.table(
        [
            {"Indicador": "Tiempo de ejecución", "Valor": "Pendiente"},
            {"Indicador": "Pruebas realizadas", "Valor": "Pendiente"},
            {"Indicador": "Comparación experimental", "Valor": "Pendiente"},
        ]
    )
    render_placeholder(
        "Gráficas",
        "Se mostrarán cuando existan mediciones reproducibles.",
    )