"""Deterministic closed-loop simulation on a virtual clock."""

from dataclasses import dataclass
from math import isclose, isfinite
from pathlib import Path
from typing import Any

import yaml

from ventbench.controllers.pid import PID
from ventbench.models.lung import LungParameters, RCLung


def _number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    result = float(value)
    if not isfinite(result):
        raise ValueError(f"{name} must be finite")
    return result


def _steps(value: float, dt: float, name: str) -> int:
    steps = round(value / dt)
    if steps < 1 or not isclose(steps * dt, value, rel_tol=1e-10, abs_tol=1e-10):
        raise ValueError(f"{name} must be a positive whole number of timesteps")
    return steps


@dataclass(frozen=True)
class Scenario:
    """Validated configuration in seconds, litres, and cmH2O."""

    dt: float
    duration: float
    cycle: float
    inspiration: float
    target: float
    lung: LungParameters
    kp: float
    ki: float
    kd: float
    maximum_pressure: float

    def __post_init__(self) -> None:
        for name in ("dt", "duration", "cycle", "inspiration", "target",
                     "kp", "ki", "kd", "maximum_pressure"):
            _number(getattr(self, name), name)
        if self.dt <= 0:
            raise ValueError("dt must be positive")
        _steps(self.duration, self.dt, "duration")
        cycle_steps = _steps(self.cycle, self.dt, "cycle")
        inspiration_steps = _steps(self.inspiration, self.dt, "inspiration")
        if inspiration_steps >= cycle_steps:
            raise ValueError("inspiration must be shorter than the cycle")
        if not self.lung.peep < self.target <= self.maximum_pressure:
            raise ValueError("target must be above PEEP and at most maximum_pressure")
        if min(self.kp, self.ki, self.kd) < 0:
            raise ValueError("PID gains must be nonnegative")
        conductance = 1 / self.lung.resistance
        if self.lung.leak_resistance is not None:
            conductance += 1 / self.lung.leak_resistance
        if self.dt * conductance / self.lung.compliance > 0.1:
            raise ValueError("dt must not exceed one tenth of the effective RC time constant")


def load_scenario(path: Path) -> Scenario:
    """Load a scenario from YAML, rejecting missing or unknown keys."""
    with path.open(encoding="utf-8") as file:
        data = yaml.safe_load(file)
    if not isinstance(data, dict):
        raise ValueError("scenario must be a YAML mapping")
    expected = {"dt", "duration", "cycle", "inspiration", "target", "lung", "pid"}
    if set(data) != expected:
        raise ValueError(f"scenario keys must be exactly {sorted(expected)}")
    lung_data, pid_data = data["lung"], data["pid"]
    if not isinstance(lung_data, dict) or not isinstance(pid_data, dict):
        raise ValueError("lung and pid must be mappings")
    if not {"resistance", "compliance", "peep"} <= set(lung_data) or set(lung_data) - {
        "resistance", "compliance", "peep", "leak_resistance"
    }:
        raise ValueError("invalid lung keys")
    if set(pid_data) != {"kp", "ki", "kd", "maximum_pressure"}:
        raise ValueError("invalid pid keys")
    lung_values = {key: _number(value, f"lung.{key}") for key, value in lung_data.items()}
    return Scenario(
        **{key: _number(data[key], key) for key in ("dt", "duration", "cycle", "inspiration", "target")},
        lung=LungParameters(**lung_values),
        **{key: _number(value, f"pid.{key}") for key, value in pid_data.items()},
    )


@dataclass(frozen=True)
class Sample:
    """End-of-step state and the command applied during that step."""

    time_s: float
    phase: str
    pressure_cm_h2o: float
    flow_l_s: float
    volume_l: float
    setpoint_cm_h2o: float
    source_pressure_cm_h2o: float
    leak_flow_l_s: float


def run(scenario: Scenario, library: Path | None = None) -> list[Sample]:
    """Run a complete simulation, resetting the PID at each phase change."""
    lung = RCLung(scenario.lung)
    n = _steps(scenario.duration, scenario.dt, "duration")
    cycle = _steps(scenario.cycle, scenario.dt, "cycle")
    inspiration = _steps(scenario.inspiration, scenario.dt, "inspiration")
    samples: list[Sample] = []
    previous_phase = ""
    with PID(
        scenario.kp, scenario.ki, scenario.kd, scenario.lung.peep,
        scenario.lung.peep, scenario.maximum_pressure, library,
    ) as pid:
        for index in range(n):
            phase = "inspiration" if index % cycle < inspiration else "expiration"
            if phase != previous_phase:
                pid.reset()
                previous_phase = phase
            setpoint = scenario.target if phase == "inspiration" else scenario.lung.peep
            source = (
                pid.step(setpoint, lung.pressure, scenario.dt)
                if phase == "inspiration"
                else scenario.lung.peep
            )
            state = lung.step(source, scenario.dt)
            samples.append(Sample(
                (index + 1) * scenario.dt, phase, state.pressure, state.flow,
                state.volume, setpoint, source, state.leak_flow,
            ))
    return samples
