"""Integration tests for the synthetic dataset in Streamlit."""

import csv
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import streamlit as st
from streamlit.testing.v1 import AppTest

from src.dataset import RECORD_COLUMNS, generate_records


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def test_generated_dataset_preview_and_navigation() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=10).run()
    app.sidebar.button(key="nav_mission_1").click().run()
    assert "medical_dataset" not in app.session_state
    assert not app.get("download_button")

    app.number_input(key="dataset_count").set_value(14)
    app.number_input(key="dataset_seed").set_value(73)
    with patch.object(st, "download_button", wraps=st.download_button) as download:
        app.button(key="generate_records").click().run()

    assert not app.exception
    records = generate_records(14, seed=73)
    assert app.session_state["medical_dataset"]["records"] == records
    assert tuple(app.dataframe[0].value.columns) == RECORD_COLUMNS
    assert app.dataframe[0].value.to_dict("records") == records[:10]
    assert app.get("download_button")[0].proto.label == "Descargar CSV"
    csv_text = download.call_args.kwargs["data"].decode("utf-8-sig")
    reader = csv.DictReader(StringIO(csv_text))
    assert tuple(reader.fieldnames) == RECORD_COLUMNS
    assert list(reader) == [
        {field: str(value) for field, value in record.items()} for record in records
    ]

    app.sidebar.button(key="nav_mission_2").click().run()
    app.sidebar.button(key="nav_mission_1").click().run()

    assert not app.exception
    assert app.session_state["medical_dataset"]["records"] == records
    assert app.number_input(key="dataset_count").value == 14
    assert app.number_input(key="dataset_seed").value == 73


def test_generating_a_new_batch_clears_previous_derived_results() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=10).run()
    app.sidebar.button(key="nav_mission_1").click().run()
    app.button(key="generate_records").click().run()
    app.session_state["medical_dataset"]["derived_results"].update(
        {"partition": {"count": 20}, "reconstruction": {"count": 20}}
    )

    app.number_input(key="dataset_count").set_value(5)
    app.number_input(key="dataset_seed").set_value(7)
    app.button(key="generate_records").click().run()

    assert not app.exception
    assert app.session_state["medical_dataset"] == {
        "records": generate_records(5, seed=7),
        "seed": 7,
        "derived_results": {},
    }
    assert app.session_state["visited_missions"] == ["mission_1"]
