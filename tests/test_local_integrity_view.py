"""Exercise the controls and their lifecycle in Streamlit."""

from pathlib import Path

from streamlit.testing.v1 import AppTest


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def _publish(app: AppTest) -> None:
    app.sidebar.button(key="nav_mission_1").click().run()
    app.button(key="generate_records").click().run()
    app.sidebar.button(key="nav_mission_2").click().run()
    app.button(key="execute_partition").click().run()
    app.sidebar.button(key="nav_mission_4").click().run()


def test_prepare_verify_modify_compare_and_restore() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=10).run()
    app.sidebar.button(key="nav_mission_4").click().run()
    assert app.button(key="integrity_prepare").disabled
    _publish(app)
    app.button(key="integrity_prepare").click().run()
    app.button(key="integrity_verify").click().run()
    assert app.success
    assert app.code[0].value == app.code[1].value
    assert [metric.value for metric in app.metric] == ["20", "20", "0"]

    app.multiselect[0].set_value(["diagnosis", "treatment"]).run()
    app.text_input[0].set_value("Diagnóstico ficticio modificado")
    app.text_input[1].set_value("Tratamiento ficticio modificado")
    app.button(key="integrity_modify").click().run()
    assert not app.success
    app.button(key="integrity_verify").click().run()
    assert app.error
    assert app.code[0].value != app.code[1].value
    assert [metric.value for metric in app.metric] == ["20", "19", "1"]
    app.selectbox(key="integrity_method").set_value("hmac").run()
    assert not app.error
    app.button(key="integrity_verify").click().run()
    demo = app.session_state["medical_dataset"]["derived_results"]["local_integrity"]
    assert demo.reports.keys() == {"xor", "hmac"}
    assert demo.reports["hmac"].detected == 1
    assert demo.legitimate[0]["diagnosis"] != demo.received[0]["diagnosis"]

    app.button(key="integrity_restore").click().run()
    assert not app.error
    assert not demo.reports
    assert demo.received == demo.legitimate
    app.button(key="integrity_verify").click().run()
    assert app.success
    assert not app.exception


def test_mode_repartition_and_new_lot_invalidate_references() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=10).run()
    _publish(app)
    app.button(key="integrity_prepare").click().run()
    app.button(key="integrity_verify").click().run()
    app.selectbox(key="integrity_mode").set_value("T").run()
    batch = app.session_state["medical_dataset"]
    assert "local_integrity" not in batch["derived_results"]
    assert not app.code
    app.button(key="integrity_prepare").click().run()
    assert batch["derived_results"]["local_integrity"].scope.mode == "T"
    app.sidebar.button(key="nav_mission_3").click().run()
    app.sidebar.button(key="nav_mission_4").click().run()
    assert app.selectbox(key="integrity_mode").value == "T"
    assert app.code

    app.sidebar.button(key="nav_mission_2").click().run()
    app.button(key="execute_partition").click().run()
    app.sidebar.button(key="nav_mission_4").click().run()
    assert "local_integrity" not in batch["derived_results"]
    assert not app.code
    app.button(key="integrity_prepare").click().run()
    assert app.code

    app.sidebar.button(key="nav_mission_1").click().run()
    app.button(key="generate_records").click().run()
    app.sidebar.button(key="nav_mission_4").click().run()
    assert app.session_state["medical_dataset"]["derived_results"] == {}
    assert app.button(key="integrity_prepare").disabled
    assert not app.code
    assert not app.exception
