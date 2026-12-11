"""Verify explicit evaluation, downloads and isolation in Streamlit."""

from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from src.experiments import run_experiments


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def test_results_run_only_on_submit_and_leave_demo_state_intact():
    app = AppTest.from_file(str(APP_PATH), default_timeout=20).run()
    app.sidebar.button(key="nav_mission_1").click().run()
    app.button(key="generate_records").click().run()
    app.sidebar.button(key="nav_mission_2").click().run()
    app.button(key="execute_partition").click().run()
    batch = app.session_state["medical_dataset"]
    partition = batch["derived_results"]["partition"]
    original_rows = [row.copy() for row in batch["records"]]

    with patch("views.results.run_experiments", wraps=run_experiments) as run:
        app.sidebar.button(key="nav_mission_7").click().run()
        assert run.call_count == 0
        assert "experimental_results" not in app.session_state
        assert app.dataframe[0].value["Misión"].tolist() == ["Partición"] * 3

        app.selectbox(key="experiment_preset").set_value("rapida").run()
        app.multiselect(key="experiment_rapida_selected").set_value(["cifrado"])
        app.text_input(key="experiment_rapida_sizes").set_value("8")
        app.number_input(key="experiment_rapida_repetitions").set_value(1)
        app.button(key="experiment_execute").click().run()
        assert run.call_count == 1
        data, files, zipped = app.session_state["experimental_results"]
        assert len(data.measurements) == 1
        assert "cifrado/cifrado_selectivo.png" in files
        assert zipped.startswith(b"PK")
        assert app.get("download_button")
        assert "Partición y cifrado" in [tab.label for tab in app.tabs]
        app.selectbox(key="experimental_metric_cifrado").set_value("savings_percent").run()
        assert run.call_count == 1

        app.text_input(key="experiment_rapida_sizes").set_value("0")
        app.button(key="experiment_execute").click().run()
        assert run.call_count == 1
        assert app.error
        assert app.session_state["experimental_results"][0] is data

    assert batch["derived_results"]["partition"] is partition
    assert batch["records"] == original_rows
    assert not app.exception
