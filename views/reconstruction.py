"""Access-profile selector for the record reconstruction stage."""

import streamlit as st

from views.components import (
    render_placeholder,
    render_process_flow,
    render_section_heading,
    render_stage_heading,
)

MISSION = {
    "title": "Reconstrucción",
    "description": "Compara las vistas previstas para cada perfil sin reconstruir datos.",
}

ACCESS_PROFILES = {
    "Hospital A": "Propietario de los datos",
    "Proveedor de nube": "Proveedor honesto, pero curioso",
    "Hospital B": "Destinatario autorizado",
    "Atacante": "Actor no autorizado",
}


def render() -> None:
    render_stage_heading(MISSION)
    input_column, control_column = st.columns([1, 1])
    with input_column:
        render_section_heading("Datos de entrada")
        st.table(
            [
                {"Partición": "Tp", "Contenido previsto": "MI en claro"},
                {"Partición": "Ta", "Contenido previsto": "QID anonimizados"},
                {"Partición": "Te", "Contenido previsto": "EID y QID cifrados"},
            ]
        )
    with control_column:
        render_section_heading("Controles")
        selected_actor = st.selectbox(
            "Perfil de acceso",
            tuple(ACCESS_PROFILES),
            key="reconstruction_actor",
        )
        st.caption(f"{ACCESS_PROFILES[selected_actor]}. La selección es solo visual.")
        st.button(
            "Reconstruir vista",
            key="reconstruct_view",
            disabled=True,
            use_container_width=True,
        )

    render_section_heading("Proceso")
    render_process_flow((selected_actor, "Autorización prevista", "Vista resultante"))
    render_section_heading("Resultados")
    render_placeholder(
        "Vista del historial",
        "No se ha aplicado autorización ni se ha reconstruido información.",
    )