"""Exercise dashboard scenarios without starting a browser server."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


def test_dashboard_runs_nominal_and_fault_scenarios() -> None:
    app = AppTest.from_file(str(ROOT / "dashboard" / "app.py"), default_timeout=30).run()
    assert not app.exception
    assert app.metric[0].value == "5"
    nominal_volume = app.metric[2].value
    app.selectbox[0].select("leak").run()
    assert not app.exception
    assert app.metric[2].value != nominal_volume
    app.selectbox[0].select("obstruction").run()
    assert not app.exception
    assert app.metric[2].value != nominal_volume
    app.selectbox[0].select("sensor_fault").run()
    assert not app.exception
    assert any("pressure_sensor" in item.value for item in app.markdown)
    app.selectbox[0].select("actuator_fault").run()
    assert not app.exception
    assert any("DEMO-001: FAIL" in item.value for item in app.markdown)
