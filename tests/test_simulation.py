"""Closed-loop C++/Python integration and scenario validation."""

from dataclasses import replace
from pathlib import Path

import pytest

from ventbench.controllers.pid import PID, default_library
from ventbench.simulation import load_scenario, run

ROOT = Path(__file__).resolve().parents[1]


def test_closed_loop_is_deterministic_and_cycles() -> None:
    scenario = load_scenario(ROOT / "scenarios" / "nominal.yaml")
    samples = run(scenario)
    assert samples == run(scenario)
    assert len(samples) == 2000
    assert samples[0].phase == "inspiration"
    assert samples[149].phase == "inspiration"
    assert samples[150].phase == "expiration"
    assert samples[400].phase == "inspiration"
    assert samples[149].pressure_cm_h2o > samples[0].pressure_cm_h2o
    assert samples[399].pressure_cm_h2o < samples[149].pressure_cm_h2o
    assert all(5 <= sample.source_pressure_cm_h2o <= 30 for sample in samples)


def test_leak_has_measurable_effect_in_closed_loop() -> None:
    nominal = run(load_scenario(ROOT / "scenarios" / "nominal.yaml"))
    leak = run(load_scenario(ROOT / "scenarios" / "leak.yaml"))
    assert leak[149].volume_l < nominal[149].volume_l
    assert leak[149].leak_flow_l_s > 0


def test_obstruction_slows_initial_inspiration_and_expiration() -> None:
    nominal = run(load_scenario(ROOT / "scenarios" / "nominal.yaml"))
    obstructed = run(load_scenario(ROOT / "scenarios" / "obstruction.yaml"))
    assert obstructed[0].flow_l_s < nominal[0].flow_l_s
    assert obstructed[49].volume_l < nominal[49].volume_l
    assert obstructed[399].volume_l > nominal[399].volume_l


def test_pid_binding_rejects_bad_inputs_and_closed_handle() -> None:
    with PID(1, 1, 0, 5, 5, 30) as pid:
        with pytest.raises(ValueError):
            pid.step(15, 5, 0)
    with pytest.raises(RuntimeError, match="closed"):
        pid.step(15, 5, 0.01)


def test_missing_library_is_reported() -> None:
    with pytest.raises(RuntimeError, match="build the C\\+\\+ controller"):
        PID(1, 1, 0, 5, 5, 30, default_library().with_name("missing-library"))


def test_unknown_scenario_key_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text("dt: 0.01\nunknown: 1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="scenario keys"):
        load_scenario(path)


def test_invalid_phase_timing_and_timestep_are_rejected() -> None:
    scenario = load_scenario(ROOT / "scenarios" / "nominal.yaml")
    with pytest.raises(ValueError, match="shorter than the cycle"):
        replace(scenario, inspiration=scenario.cycle)
    with pytest.raises(ValueError, match="effective RC"):
        replace(scenario, dt=0.1)
