"""Shared content and navigation components for the simulation stages."""

from collections.abc import Callable, Sequence

import streamlit as st


MISSIONS = (
    {
        "page": "mission_1",
        "number": 2,
        "title": "Historiales médicos",
        "description": "Clasifica los atributos de ejemplo como EID, QID o MI.",
    },
    {
        "page": "mission_2",
        "number": 3,
        "title": "Partición vertical",
        "description": "Visualiza cómo T se separa en Tp, Ta y Te.",
    },
    {
        "page": "mission_3",
        "number": 4,
        "title": "Reconstrucción",
        "description": "Compara las vistas previstas para cada perfil.",
    },
    {
        "page": "mission_4",
        "number": 5,
        "title": "Integridad local",
        "description": "Contrasta el registro original con una modificación.",
    },
    {
        "page": "mission_5",
        "number": 6,
        "title": "Integridad remota",
        "description": "Recorre las fases de comprobación de bloques.",
    },
    {
        "page": "mission_6",
        "number": 7,
        "title": "Búsqueda híbrida",
        "description": "Combina búsquedas sobre datos cifrados y en claro.",
    },
    {
        "page": "mission_7",
        "number": 8,
        "title": "Resultados",
        "description": "Panel reservado para futuras mediciones.",
    },
)

NAVIGATION_ITEMS = (("home", "1. Introducción"),) + tuple(
    (str(stage["page"]), f'{stage["number"]}. {stage["title"]}')
    for stage in MISSIONS
)

ACTORS = (
    ("Hospital A", "Propietario de los datos"),
    ("Proveedor de nube", "Honesto, pero curioso"),
    ("Hospital B", "Destinatario autorizado"),
)


def render_stage_heading(stage: dict[str, object], note: str | None = None) -> None:
    """Render a concise stage title, objective, and implementation status."""
    st.title(str(stage["title"]))
    st.markdown(
        f'<p class="stage-objective">{stage["description"]}</p>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<p class="implementation-note">'
        f'{note or "Interfaz de demostración. La operación criptográfica está pendiente."}</p>',
        unsafe_allow_html=True,
    )


def render_section_heading(title: str, subtitle: str | None = None) -> None:
    """Render a compact section label and optional description."""
    subtitle_markup = f"<p>{subtitle}</p>" if subtitle else ""
    st.markdown(
        f'<div class="section-heading"><h2>{title}</h2>{subtitle_markup}</div>',
        unsafe_allow_html=True,
    )


def render_placeholder(title: str, message: str) -> None:
    """Show a result region without implying that an operation was executed."""
    st.markdown(
        f'<div class="result-placeholder"><strong>{title}</strong>{message}</div>',
        unsafe_allow_html=True,
    )


def render_process_flow(steps: Sequence[str]) -> None:
    """Render a compact left-to-right process diagram."""
    if not steps:
        return

    column_widths = [
        width
        for index in range(len(steps))
        for width in ((1, 0.22) if index < len(steps) - 1 else (1,))
    ]
    columns = st.columns(column_widths)
    column_index = 0
    for index, step in enumerate(steps):
        with columns[column_index]:
            st.markdown(
                f'<div class="process-step">{step}</div>',
                unsafe_allow_html=True,
            )
        column_index += 1
        if index < len(steps) - 1:
            with columns[column_index]:
                st.markdown(
                    '<div class="process-arrow">→</div>',
                    unsafe_allow_html=True,
                )
            column_index += 1


def render_actor_diagram() -> None:
    """Render the authorised data path and the external threat separately."""
    columns = st.columns([1, 0.22, 1, 0.22, 1])
    for index, (name, role) in enumerate(ACTORS):
        with columns[index * 2]:
            st.markdown(
                f'<div class="actor-node"><strong>{name}</strong><span>{role}</span></div>',
                unsafe_allow_html=True,
            )
        if index < len(ACTORS) - 1:
            with columns[index * 2 + 1]:
                st.markdown(
                    '<div class="process-arrow">→</div>',
                    unsafe_allow_html=True,
                )
    st.markdown(
        '<div class="threat-note"><strong>Atacante:</strong> actor externo que puede '
        "intentar acceder o modificar la información.</div>",
        unsafe_allow_html=True,
    )


def render_stage_navigation(
    current_page: str, navigate_to: Callable[[str], None]
) -> None:
    """Render previous/next stage controls without changing visit semantics."""
    current_index = next(
        index
        for index, stage in enumerate(MISSIONS)
        if stage["page"] == current_page
    )
    previous_column, center_column, next_column = st.columns([1, 2, 1])

    with previous_column:
        if current_index > 0:
            previous = MISSIONS[current_index - 1]
            st.button(
                "Etapa anterior",
                key="mission_previous",
                on_click=navigate_to,
                args=(str(previous["page"]),),
            )
        else:
            st.button("Etapa anterior", key="mission_previous", disabled=True)

    with center_column:
        st.caption(f"Etapa {current_index + 2} de 8 · acceso libre desde el menú")

    with next_column:
        if current_index < len(MISSIONS) - 1:
            following = MISSIONS[current_index + 1]
            st.button(
                "Etapa siguiente",
                key="mission_next",
                on_click=navigate_to,
                args=(str(following["page"]),),
            )
        else:
            st.button(
                "Volver a introducción",
                key="mission_next",
                on_click=navigate_to,
                args=("home",),
            )
