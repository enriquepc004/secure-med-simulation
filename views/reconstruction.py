"""Streamlit presentation for the three simulated access modes."""

import pandas as pd
import streamlit as st

from src.encryption import generate_recipient_key
from src.partition import ALL_DATA_COLUMNS, TABLE_COLUMNS
from src.reconstruction import (
    MODE_COLUMNS,
    PROFILE_MODES,
    ReconstructionError,
    ReconstructionResult,
    reconstruct,
    required_tables,
    verify_against_original,
)
from views.components import (
    render_placeholder,
    render_process_flow,
    render_section_heading,
    render_stage_heading,
)
from views.data_generation import DATASET_STATE_KEY, PREVIEW_ROWS


MISSION = {
    "title": "Reconstrucción",
    "description": "Compara qué información puede recuperar cada perfil.",
}
MODE_LABELS = {
    "Tp": "Información médica en claro (Tp)",
    "Ts": "Historiales anonimizados (Ts)",
    "T": "Historiales originales (T)",
}
MODE_EXPLANATIONS = {
    "Tp": "Consulta directa de la información médica, sin unión ni descifrado.",
    "Ts": "Une Tp y Ta por el identificador interno, sin descifrado.",
    "T": "Recupera la clave AES, autentica y descifra Te, y la combina con Tp.",
}
TIMING_LABELS = {
    "table_validation": "Validación de tablas e identificadores",
    "direct_access": "Acceso directo a Tp",
    "anonymous_merge": "Combinación de Tp y Ta",
    "privacy_validation": "Validación de k y t en Ts",
    "key_recovery": "Recuperación de la clave AES con RSA-OAEP",
    "selective_decryption": "Descifrado selectivo (8 atributos)",
    "original_merge": "Combinación de Tp y Te descifrada",
    "type_validation": "Validación de los tipos recuperados",
    "total": "Tiempo total de la modalidad",
    "full_decryption": "Descifrado completo (12 atributos)",
    "original_validation": "Comparación con el lote original",
}


def _clear_result() -> None:
    batch = st.session_state.get(DATASET_STATE_KEY)
    if batch:
        batch["derived_results"].pop("reconstruction", None)


def _change_profile() -> None:
    _clear_result()
    profile = st.session_state["reconstruction_actor"]
    st.session_state["reconstruction_mode"] = PROFILE_MODES[profile] or "T"
    st.session_state.pop("reconstruction_wrong_key", None)


def _render_result(result: ReconstructionResult, verification_seconds: float) -> None:
    st.success(f"Coincidencia exacta de valores y tipos en {len(result.rows)} historiales.")
    if result.privacy is not None:
        privacy = result.privacy
        st.caption("MI coincide con el lote original y los QID con la anonimización publicada.")
        st.caption(
            f"k={privacy.k} y t={privacy.t:g} cumplidos. {privacy.class_count} clases, "
            f"mínimo de {privacy.smallest_class} filas y distancia máxima {privacy.max_distance:.6f}."
        )
    columns = MODE_COLUMNS[result.mode]
    st.caption(f"Atributos disponibles: {', '.join(columns)}.")
    protected = [column for column in ALL_DATA_COLUMNS if column not in columns]
    if protected:
        st.caption(f"Atributos originales protegidos: {', '.join(protected)}.")
    table = pd.DataFrame.from_records(result.rows, columns=columns)
    st.dataframe(table.head(PREVIEW_ROWS), hide_index=True)
    st.download_button(
        f"Descargar {result.mode}",
        data=table.to_csv(index=False).encode("utf-8-sig"),
        file_name=f"{result.mode}_reconstruida.csv",
        mime="text/csv",
        key="download_reconstruction",
    )
    render_section_heading("Tiempos de ejecución")
    timings = {**result.timings, "original_validation": verification_seconds}
    st.table([
        {"Operación": TIMING_LABELS[operation], "Tiempo (ms)": f"{seconds * 1000:.3f}"}
        for operation, seconds in timings.items()
    ])
    savings = result.decryption_savings_percent
    if savings is not None:
        st.caption(f"Ahorro medido del descifrado selectivo: {savings:.2f} %.")
        st.caption("El ensayo de 12 atributos se mide aparte, con el texto cifrado ya preparado.")


def render() -> None:
    render_stage_heading(MISSION)
    batch = st.session_state.get(DATASET_STATE_KEY)
    derived = batch["derived_results"] if batch else {}
    partition = derived.get("partition")
    needs_repartition = partition is not None and not getattr(partition.cloud, "partition_id", None)
    if needs_repartition:
        partition = None

    input_column, control_column = st.columns([1, 1])
    with control_column:
        render_section_heading("Controles")
        profile = st.selectbox(
            "Perfil de acceso",
            tuple(PROFILE_MODES),
            key="reconstruction_actor",
            on_change=_change_profile,
        )
        mode = st.selectbox(
            "Modalidad de acceso",
            tuple(MODE_LABELS),
            format_func=MODE_LABELS.__getitem__,
            key="reconstruction_mode",
            on_change=_clear_result,
        )
        st.caption("Los perfiles representan autorizaciones simuladas para la demostración.")
        wrong_key = False
        if partition is not None and PROFILE_MODES[profile] == mode == "T":
            wrong_key = st.radio(
                "Clave privada RSA",
                (False, True),
                format_func=lambda wrong: "Incorrecta (independiente)" if wrong else "Correcta",
                key="reconstruction_wrong_key",
                on_change=_clear_result,
            )
        execute = st.button(
            "Reconstruir vista",
            key="reconstruct_view",
            disabled=partition is None,
            use_container_width=True,
        )

    with input_column:
        render_section_heading("Datos de entrada")
        count = len(batch["records"]) if batch else 0
        st.caption(f"Historiales disponibles: {count}")
        if needs_repartition:
            render_placeholder("Vista previa", "Vuelve a ejecutar la partición para registrar el origen de las tablas.")
        elif partition is None:
            render_placeholder("Vista previa", "Ejecuta la partición vertical para continuar.")
        else:
            try:
                sources = required_tables(profile, mode)
            except ReconstructionError:
                st.caption("El perfil seleccionado no tiene acceso a las tablas de esta modalidad.")
            else:
                for name in sources:
                    with st.expander(f"Muestra de {name}"):
                        rows = partition.cloud.tables.get(name, ())
                        st.dataframe(
                            pd.DataFrame.from_records(rows[:3], columns=TABLE_COLUMNS[name]),
                            hide_index=True,
                        )
                st.caption("La reconstrucción usa las tablas internas de la sesión con su enlace por fila.")

    render_section_heading("Proceso", MODE_EXPLANATIONS[mode])
    render_process_flow((profile, MODE_LABELS[mode], "Vista resultante"))
    render_section_heading("Resultados")
    if execute:
        _clear_result()
        try:
            with st.spinner("Recuperando historiales…"):
                key = generate_recipient_key() if wrong_key else None
                result = reconstruct(partition, profile, mode, recipient_key=key)
                verification = verify_against_original(result, partition, batch["records"])
        except ReconstructionError as error:
            st.error(str(error))
        else:
            derived["reconstruction"] = (result, verification)
            derived.setdefault("reconstruction_timings", {})[mode] = {
                **result.timings,
                "original_validation": verification,
                "decryption_savings_percent": result.decryption_savings_percent,
            }

    active = derived.get("reconstruction")
    if (
        active
        and partition is not None
        and PROFILE_MODES[profile] == mode == active[0].mode
        and active[0].partition_id == partition.cloud.partition_id
        and not wrong_key
    ):
        _render_result(*active)
    else:
        render_placeholder("Vista del historial", "Ejecuta una modalidad autorizada para ver los datos.")
