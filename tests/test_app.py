"""Smoke tests for SecureMed navigation and mission screens."""

from pathlib import Path

from streamlit.testing.v1 import AppTest


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def test_home_starts_first_mission() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=10).run()

    assert not app.exception
    app.button(key="start_simulation").click().run()

    assert app.session_state["current_page"] == "mission_1"
    assert not app.exception


def test_all_missions_are_navigable_and_only_track_visits() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=10).run()

    for mission_number in range(1, 8):
        page = f"mission_{mission_number}"
        app.sidebar.button(key=f"nav_{page}").click().run()

        assert app.session_state["current_page"] == page
        assert page in app.session_state["visited_missions"]
        assert "completed_missions" not in app.session_state
        assert not app.exception


def test_reset_returns_home_and_clears_visit_progress() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=10).run()
    app.sidebar.button(key="nav_mission_1").click().run()
    app.sidebar.button(key="reset_simulation").click().run()

    assert app.session_state["current_page"] == "home"
    assert app.session_state["visited_missions"] == []
    assert not app.exception
