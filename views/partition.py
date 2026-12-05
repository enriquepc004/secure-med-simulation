"""Conceptual vertical partition of medical record attributes."""

import streamlit as st

from views.components import (
    render_placeholder,
    render_process_flow,
    render_section_heading,
    render_stage_heading,
)

MISSION = {
    "title": "Partición vertical",
    "description": "Separa conceptualmente T en información médica, anonimizada y cifrada.",
}


def render() -> None:
    render_stage_heading(MISSION)
    render_section_heading("Datos de entrada", "Estructura de ejemplo con atributos EID, QID y MI.")
    st.table(
        [{"EID": "ID de ejemplo", "QID": "Edad y región", "MI": "Información médica"}],
    )

    controls, process = st.columns([1, 2])
    with controls:
        render_section_heading("Controles")
        st.button("Anonimizar QID", disabled=True, use_container_width=True)
        st.button("Cifrar EID y QID", disabled=True, use_container_width=True)
        st.button("Publicar particiones", disabled=True, use_container_width=True)
    with process:
        render_section_heading("Proceso")
        render_process_flow(("Tabla original T", "Partición vertical", "Tp · Ta · Te"))

    render_section_heading("Resultados previstos", "Esquema de salida; las transformaciones no se han ejecutado.")
    columns = st.columns(3)
    partitions = (
        ("Tp", "MI en claro"),
        ("Ta", "QID anonimizados"),
        ("Te", "EID y QID cifrados"),
    )
    for column, (name, contents) in zip(columns, partitions):
        with column:
            render_placeholder(name, contents)
    render_placeholder(
        "Estado",
        "Las particiones son una descripción del formato esperado, no un resultado calculado.",
    )