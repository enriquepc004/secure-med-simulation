"""Streamlit views for authorized search and owner-only comparisons."""

import pandas as pd
import streamlit as st

from src.hybrid_search import (
    ALGORITHMS,
    INDEX_VERSION,
    OWNER,
    PHYSICIAN,
    EvaluationResult,
    SearchAssets,
    SearchResult,
    authorized_rows,
    evaluate_search,
    prepare_search,
    recover_ranked_record,
    search,
)
from src.reconstruction import PROFILE_MODES
from views.components import (
    render_placeholder,
    render_process_flow,
    render_section_heading,
    render_stage_heading,
)
from views.data_generation import DATASET_STATE_KEY


MISSION = {
    "title": "Búsqueda híbrida",
    "description": "Compara la búsqueda médica en claro, las coincidencias protegidas y su efecto en el ranking.",
}
STATE_KEY = "hybrid_search"


def _clear_result() -> None:
    batch = st.session_state.get(DATASET_STATE_KEY)
    if batch and (state := batch["derived_results"].get(STATE_KEY)):
        state.pop("result", None)
        state.pop("recovered", None)


def _clear_recovery(state: dict) -> None:
    state.pop("recovered", None)


def _change_profile() -> None:
    _clear_result()
    st.session_state.pop("hybrid_query", None)


def _show_indexes(assets: SearchAssets, profile: str) -> None:
    metrics = assets.preparation
    sizes = [("Médico (Tp)", metrics.medical_seconds, metrics.medical_size)]
    if profile in (OWNER, PHYSICIAN):
        sizes.append(("Protegido (EID y QID)", metrics.protected_seconds, metrics.protected_size))
    if profile == OWNER:
        sizes.append(("Referencia del propietario (T)", metrics.reference_seconds, metrics.reference_size))
    st.table([
        {"Índice": label, "Construcción (ms)": round(seconds * 1000, 3), "Tamaño (bytes)": size}
        for label, seconds, size in sizes
    ])


def _show_evaluation(evaluation: list[EvaluationResult]) -> None:
    render_section_heading("Evaluación del propietario")
    st.caption("La relevancia se comprueba por diagnóstico y, según la consulta, ciudad o sexo.")
    st.dataframe([
        {
            "Consulta": point.query,
            "Modalidad": point.mode,
            "Encontrados": point.result_count,
            "Relevantes en el lote": point.relevant_count,
            "Coincidencias protegidas": point.protected_count if point.mode.startswith("HS-") else None,
            "P@5": point.p5,
            "P@10": point.p10,
            "Búsqueda en claro (ms)": round(point.timings["clear"] * 1000, 3),
            "Búsqueda protegida (ms)": (
                round(point.timings["protected"] * 1000, 3) if "protected" in point.timings else None
            ),
            "Combinación (ms)": (
                round(point.timings["merge"] * 1000, 3) if "merge" in point.timings else None
            ),
            "Tiempo (ms)": round(point.timings["total"] * 1000, 3),
        }
        for point in evaluation
    ], hide_index=True)


def _show_results(
    assets: SearchAssets, partition, profile: str, result: SearchResult, limit: int, state: dict,
) -> None:
    protected, clear, combined = st.columns(3)
    clear.metric("Coincidencias en Tp", len(result.ranked))
    if profile == PHYSICIAN:
        total = len({record_id for matches in result.matches.values() for record_id in matches})
        protected.metric("Coincidencias protegidas", total)
        combined.metric("Resultados reordenados", len(result.ranked))
        with st.expander("Coincidencias protegidas por palabra"):
            initial = {hit.record_id: hit.original_rank for hit in result.ranked}
            st.table([
                {
                    "Término": term,
                    "Coincidencias": len(matches),
                    "Puestos iniciales en Tp (muestra)": ", ".join(map(str, sorted(
                        initial[record_id] for record_id in matches if record_id in initial
                    )[:10])) or "—",
                }
                for term, matches in result.matches.items()
            ])
            st.caption("La lista final solo reúne historiales que aparecen en la búsqueda de Tp.")

    labels = {"clear": f"Búsqueda {result.algorithm} en Tp", "protected": "Búsqueda protegida",
              "merge": "Combinación y ordenación", "total": "Tiempo total de la consulta"}
    st.table([
        {"Operación": labels[operation], "Tiempo (ms)": round(seconds * 1000, 3)}
        for operation, seconds in result.timings.items()
    ])
    rows = authorized_rows(assets.provider, profile, result, limit)
    if not rows:
        st.info("No hay historiales de Tp que coincidan con los términos de la consulta.")
        return
    table = pd.DataFrame.from_records(rows)
    st.dataframe(table, hide_index=True)
    st.download_button(
        "Descargar resultados visibles",
        data=table.to_csv(index=False).encode("utf-8-sig"),
        file_name="busqueda_securemed.csv",
        mime="text/csv", key="hybrid_download",
    )
    if profile == PHYSICIAN:
        with st.expander("Recuperar un historial original"):
            rank = st.number_input(
                "Posición del historial", min_value=1, max_value=len(rows), value=1, step=1,
                key="hybrid_recovery_rank", on_change=_clear_recovery, args=(state,),
            )
            if st.button("Recuperar historial", key="hybrid_recover"):
                _clear_recovery(state)
                try:
                    state["recovered"] = recover_ranked_record(
                        assets.provider, partition, profile, result, rank
                    )
                except ValueError as error:
                    st.error(str(error))
            if state.get("recovered") is not None:
                st.table([
                    {"Atributo": field, "Valor": str(value)}
                    for field, value in state["recovered"].items()
                ])


def render() -> None:
    render_stage_heading(MISSION, "Mecanismos y perfiles simulados sobre datos sintéticos.")
    batch = st.session_state.get(DATASET_STATE_KEY)
    derived = batch["derived_results"] if batch else {}
    partition = derived.get("partition")
    partition_id = getattr(partition.cloud, "partition_id", None) if partition is not None else None
    state = derived.get(STATE_KEY, {})
    assets = state.get("assets")
    if assets is not None and (
        assets.provider.partition_id != partition_id or assets.version != INDEX_VERSION
    ):
        derived.pop(STATE_KEY)
        state, assets = {}, None

    inputs, controls = st.columns(2)
    with controls:
        render_section_heading("Controles")
        profile = st.selectbox(
            "Perfil de acceso", (OWNER, *PROFILE_MODES), key="hybrid_profile",
            on_change=_change_profile,
        )
        mode = PROFILE_MODES.get(profile)
        if profile == OWNER:
            if st.button("Preparar índices", key="hybrid_prepare", disabled=partition_id is None):
                derived.pop(STATE_KEY, None)
                state, assets = {}, None
                try:
                    with st.spinner("Construyendo los índices de esta partición…"):
                        assets = prepare_search(partition, batch["records"], profile)
                except ValueError as error:
                    st.error(str(error))
                else:
                    state = {"assets": assets}
                    derived[STATE_KEY] = state
            if assets is not None and st.button("Comparar las cuatro modalidades", key="hybrid_evaluate"):
                state.pop("evaluation", None)
                try:
                    with st.spinner("Midiendo las consultas de referencia…"):
                        state["evaluation"] = evaluate_search(assets, batch["records"], profile)
                except ValueError as error:
                    st.error(str(error))
        elif mode is not None:
            query = st.text_input("Consulta por palabras clave", key="hybrid_query", on_change=_clear_result)
            algorithm = st.selectbox("Relevancia", ALGORITHMS, key="hybrid_algorithm", on_change=_clear_result)
            limit = st.number_input(
                "Máximo de resultados mostrados", min_value=1, max_value=100, value=10,
                step=1, key="hybrid_limit", on_change=_clear_recovery, args=(state,),
            )
            if st.button("Ejecutar búsqueda", key="hybrid_execute", disabled=assets is None):
                _clear_result()
                try:
                    state["result"] = search(
                        assets.provider, profile, query, algorithm,
                        keys=assets.recipient_keys if profile == PHYSICIAN else None,
                    )
                except ValueError as error:
                    st.error(str(error))
        else:
            st.warning("El perfil seleccionado no está autorizado para consultar los índices.")

    with inputs:
        render_section_heading("Datos de entrada")
        if partition_id is None:
            render_placeholder("Índices", "Ejecuta la partición vertical para continuar.")
        elif mode is not None or profile == OWNER:
            st.caption(f"Historiales disponibles: {len(partition.cloud.record_ids):,}")
            if assets is None:
                render_placeholder("Índices", "El propietario debe preparar los índices de la partición.")
            else:
                _show_indexes(assets, profile)
                if mode is not None:
                    st.caption(f"Ejemplos de diagnóstico del lote: {', '.join(assets.examples)}.")
                    if profile == PHYSICIAN:
                        st.caption("Puedes combinar un diagnóstico con una ciudad o un código postal ficticio.")

    render_section_heading("Proceso")
    phases = (
        ("Búsqueda protegida y en claro", "Combinar coincidencias", "Ordenar por relevancia")
        if profile in (OWNER, PHYSICIAN)
        else ("Búsqueda en Tp", "Calcular relevancia", "Ordenar resultados")
    )
    render_process_flow(phases)
    render_section_heading("Resultados")
    result = state.get("result")
    if profile == OWNER and state.get("evaluation"):
        _show_evaluation(state["evaluation"])
    elif assets is not None and result is not None and result.profile == profile:
        _show_results(assets, partition, profile, result, limit, state)
    else:
        render_placeholder("Búsqueda", "Ejecuta una consulta autorizada para obtener resultados.")
