"""Verify search controls, role visibility and index lifecycle through Streamlit."""

import csv
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import streamlit as st
from streamlit.testing.v1 import AppTest

from src.hybrid_search import OWNER, PHYSICIAN
from src.reconstruction import PROFILE_MODES


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"
CLINICAL = next(profile for profile, mode in PROFILE_MODES.items() if mode == "Tp")
EPIDEMIOLOGY = next(profile for profile, mode in PROFILE_MODES.items() if mode == "Ts")
UNAUTHORIZED = next(profile for profile, mode in PROFILE_MODES.items() if mode is None)


def _publish(app: AppTest) -> None:
    app.sidebar.button(key="nav_mission_1").click().run()
    app.button(key="generate_records").click().run()
    app.sidebar.button(key="nav_mission_2").click().run()
    app.button(key="execute_partition").click().run()
    app.sidebar.button(key="nav_mission_6").click().run()


def test_owner_evaluation_and_authorized_recipient_controls() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=20).run()
    app.sidebar.button(key="nav_mission_6").click().run()
    assert app.button(key="hybrid_prepare").disabled
    _publish(app)
    app.button(key="hybrid_prepare").click().run()
    app.button(key="hybrid_evaluate").click().run()
    state = app.session_state["medical_dataset"]["derived_results"]["hybrid_search"]
    assert len(state["evaluation"]) == 12
    assert {"P@5", "P@10"} <= set(app.dataframe[0].value.columns)
    assert not app.get("download_button")

    app.selectbox(key="hybrid_profile").set_value(PHYSICIAN).run()
    app.selectbox(key="hybrid_algorithm").set_value("BM25").run()
    app.text_input(key="hybrid_query").set_value("Asma Villa Ejemplo").run()
    app.button(key="hybrid_execute").click().run()
    assert "Coincidencias protegidas" in app.dataframe[0].value
    assert any(label.label == "Coincidencias protegidas" for label in app.metric)
    app.button(key="hybrid_recover").click().run()
    assert "record_id" in state["recovered"]

    app.selectbox(key="hybrid_profile").set_value(EPIDEMIOLOGY).run()
    assert not app.get("download_button")
    assert app.text_input(key="hybrid_query").value == ""
    assert state.keys() == {"assets", "evaluation"}
    app.text_input(key="hybrid_query").set_value("Asma").run()
    app.number_input(key="hybrid_limit").set_value(2).run()
    with patch.object(st, "download_button", wraps=st.download_button) as download:
        app.button(key="hybrid_execute").click().run()
    rows = app.dataframe[0].value
    assert {"age", "sex", "city", "postal_code"} <= set(rows)
    assert not {"record_id", "name", "personal_id", "Coincidencias protegidas"} & set(rows)
    reader = csv.DictReader(StringIO(download.call_args.kwargs["data"].decode("utf-8-sig")))
    assert set(reader.fieldnames) == set(rows.columns)
    assert len(list(reader)) == 2
    assert not any(button.key == "hybrid_recover" for button in app.button)

    app.selectbox(key="hybrid_profile").set_value(CLINICAL).run()
    app.text_input(key="hybrid_query").set_value("Asma").run()
    app.button(key="hybrid_execute").click().run()
    assert "age" not in app.dataframe[0].value
    app.selectbox(key="hybrid_profile").set_value(UNAUTHORIZED).run()
    assert not app.dataframe and not app.get("download_button")
    assert not app.metric and not app.exception


def test_indices_are_reused_and_invalidated_for_new_keys_partitions_and_batches() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=20).run()
    _publish(app)
    app.button(key="hybrid_prepare").click().run()
    batch = app.session_state["medical_dataset"]
    key = "hybrid_search"
    initial = batch["derived_results"][key]["assets"]
    app.selectbox(key="hybrid_profile").set_value(CLINICAL).run()
    app.text_input(key="hybrid_query").set_value("Asma").run()
    app.button(key="hybrid_execute").click().run()
    assert batch["derived_results"][key]["assets"] is initial
    app.text_input(key="hybrid_query").set_value("...").run()
    app.button(key="hybrid_execute").click().run()
    assert app.error and not app.get("download_button")

    app.selectbox(key="hybrid_profile").set_value(OWNER).run()
    app.button(key="hybrid_prepare").click().run()
    newer = batch["derived_results"][key]
    assert newer.keys() == {"assets"}
    assert newer["assets"].provider.index_id != initial.provider.index_id
    assert newer["assets"].recipient_keys != initial.recipient_keys

    app.sidebar.button(key="nav_mission_2").click().run()
    app.button(key="execute_partition").click().run()
    app.sidebar.button(key="nav_mission_6").click().run()
    assert key not in batch["derived_results"]
    assert not app.get("download_button")
    app.selectbox(key="hybrid_profile").set_value(OWNER).run()
    app.button(key="hybrid_prepare").click().run()
    assert key in batch["derived_results"]

    app.sidebar.button(key="nav_mission_1").click().run()
    app.button(key="generate_records").click().run()
    app.sidebar.button(key="nav_mission_6").click().run()
    assert app.session_state["medical_dataset"]["derived_results"] == {}
    assert not app.exception
