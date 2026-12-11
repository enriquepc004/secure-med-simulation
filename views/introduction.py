"""Introduction to the medical data-sharing scenario."""

from collections.abc import Callable

import streamlit as st

from views.components import MISSIONS, render_actor_diagram, render_section_heading


def render(visited_missions: list[str], navigate_to: Callable[[str], None]) -> None:
    """Render the introduction and the authorised data-sharing path."""
    title_column, control_column = st.columns([3, 1])
    with title_column:
        st.title("SecureMed")
        st.markdown("**Privacy Lab**")
        st.write(
            "Hospital A comparte historiales médicos con Hospital B mediante "
            "un proveedor de nube que no debe conocer más información de la necesaria."
        )
        st.caption(
            "Simulación con historiales sintéticos inspirada en Yang, Li y Niu (2015). "
            "El panel de resultados permite repetir los experimentos."
        )
    with control_column:
        st.progress(
            len(visited_missions) / len(MISSIONS),
            text=f"{len(visited_missions)} de {len(MISSIONS)} etapas visitadas",
        )
        st.button(
            "Comenzar simulación",
            key="start_simulation",
            type="primary",
            use_container_width=True,
            on_click=navigate_to,
            args=("mission_1",),
        )

    render_section_heading(
        "Flujo de compartición",
        "El proveedor almacena los datos y el atacante permanece fuera del flujo autorizado.",
    )
    render_actor_diagram()
