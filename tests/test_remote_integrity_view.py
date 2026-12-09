"""Verify the remote-integrity workflow and invalidation through Streamlit."""

from pathlib import Path

from streamlit.testing.v1 import AppTest


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def _publish(app: AppTest) -> None:
    app.sidebar.button(key="nav_mission_1").click().run()
    app.button(key="generate_records").click().run()
    app.sidebar.button(key="nav_mission_2").click().run()
    app.button(key="execute_partition").click().run()
    app.sidebar.button(key="nav_mission_5").click().run()


def test_prepare_check_damage_experiment_and_restore() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=20).run()
    app.sidebar.button(key="nav_mission_5").click().run()
    assert app.button(key="remote_prepare").disabled
    _publish(app)
    app.number_input(key="remote_block_size").set_value(256).run()
    app.button(key="remote_prepare").click().run()
    batch = app.session_state["medical_dataset"]
    derived = batch["derived_results"]
    demo = derived["remote_integrity"]
    partition_bytes = derived["partition"].csv_exports["Tp"]
    assert demo.file_size == len(partition_bytes)
    assert b"".join(demo.legitimate) == partition_bytes
    count = len(demo.owner.tags)
    app.number_input(key="remote_checked").set_value(count).run()
    app.button(key="remote_execute").click().run()
    assert app.success
    assert demo.last_result.accepted
    assert app.code[0].value == app.code[1].value

    app.number_input(key="remote_deleted").set_value(1).run()
    app.button(key="remote_apply").click().run()
    assert demo.deleted_count == 1
    assert not app.success
    app.button(key="remote_execute").click().run()
    assert demo.last_result.proof.value is None
    assert "Falta al menos un bloque" in app.error[0].value
    app.number_input(key="remote_repetitions").set_value(4).run()
    app.button(key="remote_experiment").click().run()
    assert demo.experiments[-1].failed == 4
    assert demo.experiments[-1].theory == 1
    assert any("Frecuencia de detección" in table.value for table in app.table)
    app.number_input(key="remote_repetitions").set_value(5).run()
    assert not demo.experiments
    assert demo.last_result is not None

    app.button(key="remote_restore").click().run()
    assert demo.deleted_count == 0
    assert demo.last_result is None and not demo.experiments
    app.number_input(key="remote_altered").set_value(1).run()
    app.button(key="remote_apply").click().run()
    app.button(key="remote_execute").click().run()
    assert demo.last_result.proof.value is not None
    assert "no coincide" in app.error[0].value
    assert derived["partition"].csv_exports["Tp"] == partition_bytes
    assert not app.exception


def test_table_block_size_setup_partition_and_batch_invalidate_state() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=20).run()
    _publish(app)
    app.button(key="remote_prepare").click().run()
    batch = app.session_state["medical_dataset"]
    derived = batch["derived_results"]
    before = derived["remote_integrity"]
    app.button(key="remote_execute").click().run()

    app.button(key="remote_prepare").click().run()
    assert derived["remote_integrity"].owner.public.modulus != before.owner.public.modulus
    assert not app.code
    app.selectbox(key="remote_table").set_value("Te").run()
    assert "remote_integrity" not in derived
    app.button(key="remote_prepare").click().run()
    assert derived["remote_integrity"].scope.table == "Te"

    app.number_input(key="remote_block_size").set_value(512).run()
    assert "remote_integrity" not in derived
    app.button(key="remote_prepare").click().run()
    assert derived["remote_integrity"].scope.block_size == 512
    app.sidebar.button(key="nav_mission_2").click().run()
    app.button(key="execute_partition").click().run()
    app.sidebar.button(key="nav_mission_5").click().run()
    assert "remote_integrity" not in batch["derived_results"]
    assert not app.code

    app.button(key="remote_prepare").click().run()
    app.sidebar.button(key="nav_mission_1").click().run()
    app.button(key="generate_records").click().run()
    app.sidebar.button(key="nav_mission_5").click().run()
    assert app.session_state["medical_dataset"]["derived_results"] == {}
    assert app.button(key="remote_prepare").disabled
    assert not app.exception
