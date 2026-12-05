"""Local integrity comparison interface."""

import streamlit as st

from views.components import (
    render_placeholder,
    render_process_flow,
    render_section_heading,
    render_stage_heading,
)

MISSION = {
    "title": "Integridad local",
    "description": "Compara un registro original con una versión que podría haber sido alterada.",
}


def render() -> None:
    render_stage_heading(MISSION)
    input_column, control_column = st.columns([1, 1])
    with input_column:
        render_section_heading("Datos de entrada", "Registro sintético reservado para la demostración.")
        st.table(
            [{"Campo": "Identificador", "Valor de ejemplo": "REGISTRO-01"}],
        )
    with control_column:
        render_section_heading("Controles")
        st.button("Modificar registro", disabled=True, use_container_width=True)
        st.button("Verificar integridad", disabled=True, use_container_width=True)

    render_section_heading("Proceso")
    render_process_flow(("Registro original", "Resumen criptográfico o HMAC", "Comparación"))
    render_section_heading("Resultados")
    result_columns = st.columns(2)
    with result_columns[0]:
        render_placeholder("Registro modificado", "No se ha alterado ningún dato.")
    with result_columns[1]:
        render_placeholder(
            "Verificación",
            "No se han calculado resúmenes ni detectado ataques.",
        )