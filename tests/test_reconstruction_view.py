"""Verify reconstruction and state invalidation through Streamlit."""

import csv
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import streamlit as st
from streamlit.testing.v1 import AppTest

from src.dataset import RECORD_COLUMNS
from src.reconstruction import MODE_COLUMNS


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def _publish_batch(app: AppTest) -> None:
    app.sidebar.button(key="nav_mission_1").click().run()
    app.button(key="generate_records").click().run()
    app.sidebar.button(key="nav_mission_2").click().run()
    app.button(key="execute_partition").click().run()
    app.sidebar.button(key="nav_mission_3").click().run()
    assert not app.exception


def test_full_view_csv_wrong_key_and_unauthorized_profile() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=10).run()
    app.sidebar.button(key="nav_mission_3").click().run()
    assert app.button(key="reconstruct_view").disabled
    assert not app.get("download_button")
    _publish_batch(app)

    app.selectbox(key="reconstruction_actor").set_value("Médico autorizado").run()
    assert app.selectbox(key="reconstruction_mode").value == "T"
    with patch.object(st, "download_button", wraps=st.download_button) as download:
        app.button(key="reconstruct_view").click().run()
    assert not app.exception
    assert "Coincidencia exacta" in app.success[0].value
    assert tuple(app.dataframe[-1].value.columns) == RECORD_COLUMNS
    batch = app.session_state["medical_dataset"]
    derived = batch["derived_results"]
    assert derived["reconstruction"][0].rows == batch["records"]
    assert derived["reconstruction_timings"]["T"]["full_decryption"] > 0
    reader = csv.DictReader(StringIO(download.call_args.kwargs["data"].decode("utf-8-sig")))
    assert tuple(reader.fieldnames) == RECORD_COLUMNS
    assert list(reader) == [
        {field: str(value) for field, value in row.items()} for row in batch["records"]
    ]

    app.radio(key="reconstruction_wrong_key").set_value(True).run()
    assert not app.success
    assert not app.get("download_button")
    app.button(key="reconstruct_view").click().run()
    assert "clave privada RSA" in app.error[0].value
    assert "reconstruction" not in app.session_state["medical_dataset"]["derived_results"]
    assert not app.get("download_button")

    app.selectbox(key="reconstruction_actor").set_value("Destinatario no autorizado").run()
    app.button(key="reconstruct_view").click().run()
    assert "no está autorizado" in app.error[0].value
    assert not app.dataframe
    assert not app.get("download_button")
    assert not app.exception


def test_restricted_views_and_batch_invalidation() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=10).run()
    _publish_batch(app)
    app.button(key="reconstruct_view").click().run()
    assert tuple(app.dataframe[-1].value.columns) == MODE_COLUMNS["Tp"]

    app.selectbox(key="reconstruction_actor").set_value("Investigador epidemiológico").run()
    assert not app.get("download_button")
    assert app.selectbox(key="reconstruction_mode").value == "Ts"
    app.button(key="reconstruct_view").click().run()
    assert tuple(app.dataframe[-1].value.columns) == MODE_COLUMNS["Ts"]
    assert any("cumplidos" in caption.value for caption in app.caption)

    app.selectbox(key="reconstruction_mode").set_value("T").run()
    assert not app.get("download_button")
    app.button(key="reconstruct_view").click().run()
    assert "no está autorizado" in app.error[0].value

    app.selectbox(key="reconstruction_mode").set_value("Ts").run()
    app.button(key="reconstruct_view").click().run()
    assert app.get("download_button")
    app.sidebar.button(key="nav_mission_2").click().run()
    app.button(key="execute_partition").click().run()
    app.sidebar.button(key="nav_mission_3").click().run()
    assert app.session_state["medical_dataset"]["derived_results"].keys() == {"partition"}
    assert not app.get("download_button")
    app.button(key="reconstruct_view").click().run()
    assert app.get("download_button")

    app.sidebar.button(key="nav_mission_1").click().run()
    app.button(key="generate_records").click().run()
    app.sidebar.button(key="nav_mission_3").click().run()
    assert app.session_state["medical_dataset"]["derived_results"] == {}
    assert app.button(key="reconstruct_view").disabled
    assert not app.get("download_button")
    assert not app.exception
