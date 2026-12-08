"""Streamlit integration for publishing and replacing partitions."""

from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from src.partition import TABLE_COLUMNS


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def test_partition_requires_data_and_displays_only_projected_columns() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=10).run()
    app.sidebar.button(key="nav_mission_2").click().run()
    assert app.button(key="execute_partition").disabled
    assert not app.get("download_button")
    assert any("Historiales disponibles: 0" == caption.value for caption in app.caption)

    app.sidebar.button(key="nav_mission_1").click().run()
    app.number_input(key="dataset_count").set_value(12)
    app.button(key="generate_records").click().run()
    app.sidebar.button(key="nav_mission_2").click().run()
    app.number_input(key="partition_k").set_value(3)
    app.number_input(key="partition_t").set_value(0.0)
    app.button(key="execute_partition").click().run()

    assert not app.exception
    partition = app.session_state["medical_dataset"]["derived_results"]["partition"]
    assert partition.anonymization.k == 3
    assert partition.anonymization.t == 0
    assert partition.anonymization.smallest_class >= 3
    assert partition.anonymization.max_distance == 0
    assert [tuple(table.value.columns) for table in app.dataframe] == [
        TABLE_COLUMNS["Ta"], *TABLE_COLUMNS.values()
    ]
    assert [len(table.value) for table in app.dataframe] == [10, 10, 10, 10]
    assert [download.proto.label for download in app.get("download_button")] == [
        "Descargar Tp", "Descargar Ta", "Descargar Te"
    ]
    assert "cumplidos" in app.success[0].value


def test_repartition_failure_and_regeneration_invalidate_derived_state() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=10).run()
    app.sidebar.button(key="nav_mission_1").click().run()
    app.button(key="generate_records").click().run()
    app.sidebar.button(key="nav_mission_2").click().run()
    app.button(key="execute_partition").click().run()
    batch = app.session_state["medical_dataset"]
    old_key = batch["derived_results"]["partition"].recipient_key
    batch["derived_results"]["reconstruction"] = object()

    app.button(key="execute_partition").click().run()
    derived = app.session_state["medical_dataset"]["derived_results"]
    assert derived.keys() == {"partition"}
    assert derived["partition"].recipient_key is not old_key

    with patch("views.partition.partition_records", side_effect=ValueError("Sin generalización válida.")):
        app.button(key="execute_partition").click().run()
    assert not app.exception
    assert app.error[0].value == "Sin generalización válida."
    assert app.session_state["medical_dataset"]["derived_results"] == {}
    assert not app.get("download_button")
    assert not app.success

    app.button(key="execute_partition").click().run()
    assert "partition" in app.session_state["medical_dataset"]["derived_results"]
    app.sidebar.button(key="nav_mission_1").click().run()
    app.number_input(key="dataset_count").set_value(1)
    app.button(key="generate_records").click().run()
    app.sidebar.button(key="nav_mission_2").click().run()

    assert app.session_state["medical_dataset"]["derived_results"] == {}
    assert not app.get("download_button")
    assert not app.exception
    assert app.number_input(key="partition_k").value == 1
