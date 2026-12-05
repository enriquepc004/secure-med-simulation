"""SecureMed — Privacy Lab Streamlit entry point."""

import streamlit as st

from assets.styles import apply_theme
from views import (
    data_generation,
    hybrid_search,
    introduction,
    local_integrity,
    partition,
    reconstruction,
    remote_integrity,
    results,
)
from views.components import MISSIONS, NAVIGATION_ITEMS, render_stage_navigation


PAGE_VIEWS = {
    "mission_1": data_generation.render,
    "mission_2": partition.render,
    "mission_3": reconstruction.render,
    "mission_4": local_integrity.render,
    "mission_5": remote_integrity.render,
    "mission_6": hybrid_search.render,
    "mission_7": results.render,
}


def navigate_to(page: str) -> None:
    """Update navigation state; visiting a mission is not completion."""
    st.session_state.current_page = page


def reset_simulation() -> None:
    """Return to the welcome screen and clear only the visit history."""
    st.session_state.current_page = "home"
    st.session_state.visited_missions = []


def render_sidebar() -> None:
    """Render compact navigation with a single selected stage."""
    with st.sidebar:
        st.markdown(
            '<div class="sidebar-brand"><strong>SecureMed</strong>'
            "<span>Privacy Lab</span></div>",
            unsafe_allow_html=True,
        )
        st.markdown('<div class="sidebar-section">Simulación</div>', unsafe_allow_html=True)
        for page, label in NAVIGATION_ITEMS:
            st.button(
                label,
                key=f"nav_{page}",
                use_container_width=True,
                type="primary" if st.session_state.current_page == page else "secondary",
                on_click=navigate_to,
                args=(page,),
            )

        visited = st.session_state.visited_missions
        st.markdown("---")
        st.caption("Etapas visitadas")
        st.progress(
            len(visited) / len(MISSIONS),
            text=f"{len(visited)} de {len(MISSIONS)}",
        )
        st.button(
            "Reiniciar simulación",
            key="reset_simulation",
            use_container_width=True,
            on_click=reset_simulation,
        )


def main() -> None:
    st.set_page_config(
        page_title="SecureMed — Privacy Lab",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    apply_theme()
    st.session_state.setdefault("current_page", "home")
    st.session_state.setdefault("visited_missions", [])

    current_page = st.session_state.current_page
    if current_page != "home" and current_page not in st.session_state.visited_missions:
        st.session_state.visited_missions.append(current_page)

    render_sidebar()
    if current_page == "home":
        introduction.render(st.session_state.visited_missions, navigate_to)
        return

    PAGE_VIEWS[current_page]()
    st.markdown("---")
    render_stage_navigation(current_page, navigate_to)


if __name__ == "__main__":
    main()