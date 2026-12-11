"""Local integrity demonstration over a copy of an authorized view."""

import streamlit as st

from src.local_integrity import METHODS, IntegrityDemo, IntegrityScope, prepare_integrity
from src.reconstruction import MODE_COLUMNS, PROFILE_MODES, reconstruct, verify_against_original
from views.components import (
    render_placeholder,
    render_process_flow,
    render_section_heading,
    render_stage_heading,
)
from views.data_generation import DATASET_STATE_KEY


MISSION = {
    "title": "Integridad local",
    "description": "Comprueba los historiales recibidos frente a referencias creadas sobre datos legítimos.",
}
MODE_LABELS = {
    "Tp": "Tp · Información médica",
    "Ts": "Ts · Historiales anonimizados",
    "T": "T · Historiales originales",
}
STATUS_LABELS = {
    "ok": "Coincide con la referencia",
    "mismatch": "El resumen no coincide",
    "unexpected_id": "Identificador ajeno al lote",
    "duplicate_id": "Identificador duplicado",
    "invalid_row": "Identificador o esquema inválido",
    "missing_reference": "Falta la referencia",
    "invalid_reference": "Referencia inválida",
}


def _edit_controls(demo: IntegrityDemo, index: int) -> None:
    columns = MODE_COLUMNS[demo.scope.mode]
    fields = st.multiselect(
        "Atributos que quieres modificar",
        columns,
        default=["diagnosis"],
        key=f"integrity_fields_{demo.scope.mode}",
    )
    changes = {}
    for column in fields:
        value = demo.received[index][column]
        key = f"integrity_value_{demo.scope.partition_id}_{demo.scope.mode}_{index}_{demo.revision}_{column}"
        if type(value) is int:
            changes[column] = st.number_input(column, value=value, step=1, key=key)
        else:
            changes[column] = st.text_input(column, value=value, key=key)

    edit, restore = st.columns(2)
    if edit.button("Modificar copia", key="integrity_modify", disabled=not fields):
        demo.edit(index, changes)
    restore.button("Restaurar copia", key="integrity_restore", on_click=demo.restore)


def _render_results(demo: IntegrityDemo, index: int, method: str) -> None:
    columns = MODE_COLUMNS[demo.scope.mode]
    record = demo.legitimate[index]
    received = demo.received[index]
    references = demo.references[method]
    report = demo.reports.get(method)

    comparison, checks = st.columns(2)
    with comparison:
        render_section_heading("Comparación del historial")
        st.table([
            {"Atributo": column, "Original": str(record[column]), "Recibido": str(received[column])}
            for column in columns
        ])
    with checks:
        render_section_heading("Resúmenes del historial")
        st.caption("Referencia del historial legítimo")
        reference = references.tags.get(record["record_id"])
        st.code(reference.hex() if isinstance(reference, bytes) else "No disponible", language=None)
        if report is None:
            st.info("Ejecuta la verificación para calcular el resumen de la copia recibida.")
        else:
            selected = report.checks[index]
            st.caption("Resumen recalculado")
            st.code(
                selected.calculated.hex() if selected.calculated is not None else "No calculable",
                language=None,
            )
            st.caption(STATUS_LABELS[selected.status])

    if report is not None:
        if report.valid:
            st.success("Todos los historiales recibidos coinciden con sus referencias.")
        else:
            st.error("La comprobación del lote ha fallado. Revisa las discrepancias indicadas.")
            if any((
                report.missing_records, report.missing_references,
                report.unexpected_references, report.invalid_references,
            )):
                st.caption(
                    f"Filas ausentes: {len(report.missing_records)}. "
                    f"Referencias ausentes: {len(report.missing_references)}. "
                    f"Referencias ajenas: {len(report.unexpected_references)}. "
                    f"Referencias inválidas: {len(report.invalid_references)}."
                )
            st.dataframe([
                {"Historial": position, "Comprobación": STATUS_LABELS[check.status]}
                for position, check in enumerate(report.checks, start=1)
                if check.status != "ok"
            ], hide_index=True)
        count, passed, detected = st.columns(3)
        count.metric("Historiales verificados", len(report.checks))
        passed.metric("Comprobación superada", report.passed)
        detected.metric("Alteraciones detectadas", report.detected)

    render_section_heading("Comparación de mecanismos", "Tiempos de la vista actual.")
    st.table([
        {
            "Mecanismo": label,
            "Generación (ms)": f"{demo.references[name].seconds * 1000:.3f}",
            "Verificación (ms)": (
                f"{demo.reports[name].seconds * 1000:.3f}" if name in demo.reports else "Pendiente"
            ),
            "Resúmenes (bytes)": demo.references[name].size_bytes,
        }
        for name, label in METHODS.items()
    ])


def render() -> None:
    render_stage_heading(MISSION, "Demostración con historiales sintéticos.")
    batch = st.session_state.get(DATASET_STATE_KEY)
    derived = batch["derived_results"] if batch else {}
    partition = derived.get("partition")
    partition_id = getattr(partition.cloud, "partition_id", None) if partition is not None else None
    demo = derived.get("local_integrity")
    if demo is not None and demo.scope.partition_id == partition_id:
        st.session_state.setdefault("integrity_mode", demo.scope.mode)
    inputs, controls = st.columns(2)
    with controls:
        render_section_heading("Controles")
        mode = st.selectbox(
            "Vista de datos", tuple(MODE_LABELS), format_func=MODE_LABELS.__getitem__,
            key="integrity_mode",
        )
        method = st.selectbox(
            "Mecanismo", tuple(METHODS), format_func=METHODS.__getitem__,
            key="integrity_method",
        )
        scope = IntegrityScope(partition_id, mode) if partition_id else None
        if demo is not None and demo.scope != scope:
            derived.pop("local_integrity")
            demo = None
        if st.button(
            "Generar referencias", key="integrity_prepare", disabled=scope is None or demo is not None,
        ):
            profile = next(profile for profile, allowed in PROFILE_MODES.items() if allowed == mode)
            try:
                with st.spinner("Preparando referencias de los datos legítimos…"):
                    result = reconstruct(partition, profile, mode, benchmark_full=False)
                    verify_against_original(result, partition, batch["records"])
                    demo = prepare_integrity(result)
            except ValueError as error:
                st.error(str(error))
            else:
                derived["local_integrity"] = demo

    with inputs:
        render_section_heading("Datos de entrada")
        count = len(partition.cloud.record_ids) if scope is not None else 0
        st.caption(f"Historiales disponibles: {count}")
        if scope is None:
            render_placeholder("Vista previa", "Ejecuta la partición vertical para continuar.")
        elif demo is None:
            render_placeholder("Vista previa", "Genera las referencias para trabajar con la vista seleccionada.")
        else:
            position = st.number_input(
                "Historial ficticio", min_value=1, max_value=count, value=1, step=1,
                key=f"integrity_record_{partition_id}_{mode}",
            )
            index = position - 1
            st.caption("Los cambios se aplican a la copia recibida.")
    if demo is not None:
        with controls:
            _edit_controls(demo, index)
            if st.button("Verificar integridad", key="integrity_verify"):
                demo.verify(method)

    render_section_heading("Proceso")
    render_process_flow(("Historial legítimo", METHODS[method], "Comparación de resúmenes"))
    if method == "xor":
        st.caption("SHA-256 con XOR requiere conservar una referencia de confianza.")
    else:
        st.caption("Hospital A y el destinatario autorizado comparten la clave de HMAC.")
    render_section_heading("Resultados")
    if demo is None:
        render_placeholder("Verificación", "Los resultados aparecerán al verificar una copia recibida.")
    else:
        _render_results(demo, index, method)
