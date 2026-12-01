"""Deterministic closed-loop simulation on a virtual clock."""

from dataclasses import dataclass, field, replace
from math import isclose, isfinite
from pathlib import Path
from typing import Any, Iterator

import yaml

from ventbench.controllers.pid import PID
from ventbench.fault_injection.faults import FaultConfig, Sensor, SensorFault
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
    seed: int = 0
    faults: FaultConfig = field(default_factory=FaultConfig)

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
        if isinstance(self.seed, bool) or not isinstance(self.seed, int):
            raise ValueError("seed must be an integer")
        if not isinstance(self.faults, FaultConfig):
            raise ValueError("faults must be a FaultConfig")
        if self.faults.start_s >= self.duration:
            raise ValueError("fault start must be before duration")
        if self.faults.start_s:
            _steps(self.faults.start_s, self.dt, "fault start")
        if self.faults.end_s is not None:
            _steps(self.faults.end_s, self.dt, "fault end")
            if self.faults.end_s > self.duration:
                raise ValueError("fault end must not exceed duration")
        if self.faults.actuator_max is not None and not (
            self.lung.peep <= self.faults.actuator_max < self.maximum_pressure
        ):
            raise ValueError("fault actuator_max must be between PEEP and maximum_pressure")
        for lung in (self.lung, self.faulted_lung()):
            lung.validate_timestep(self.dt)

    def faulted_lung(self) -> LungParameters:
        """Return effective mechanics while the configured fault is active."""
        baseline_leak = self.lung.leak_resistance
        fault_leak = self.faults.leak_resistance
        if baseline_leak is not None and fault_leak is not None:
            leak = 1 / (1 / baseline_leak + 1 / fault_leak)
        else:
            leak = baseline_leak if fault_leak is None else fault_leak
        return replace(
            self.lung,
            resistance=self.lung.resistance * self.faults.resistance_multiplier,
            compliance=self.lung.compliance * self.faults.compliance_multiplier,
            leak_resistance=leak,
        )


def load_scenario(path: Path) -> Scenario:
    """Load a scenario from YAML, rejecting missing or unknown keys."""
    with path.open(encoding="utf-8") as file:
        data = yaml.safe_load(file)
    if not isinstance(data, dict):
        raise ValueError("scenario must be a YAML mapping")
    expected = {"dt", "duration", "cycle", "inspiration", "target", "lung", "pid"}
    if not expected <= set(data) or set(data) - expected - {"seed", "faults"}:
        raise ValueError(f"scenario keys must include {sorted(expected)}, with optional seed and faults")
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
    seed = data.get("seed", 0)
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")
    fault_data = data.get("faults", {})
    if not isinstance(fault_data, dict):
        raise ValueError("faults must be a mapping")
    if any(not isinstance(key, str) for key in fault_data):
        raise ValueError("fault keys must be strings")
    fault_keys = {
        "start_s", "end_s", "leak_resistance", "resistance_multiplier",
        "compliance_multiplier", "actuator_max", "communication_loss",
        "pressure_sensor", "flow_sensor", "volume_sensor",
    }
    if set(fault_data) - fault_keys:
        raise ValueError(f"unknown fault keys: {sorted(set(fault_data) - fault_keys)}")
    sensor_names = {"pressure_sensor", "flow_sensor", "volume_sensor"}
    fault_values: dict[str, Any] = {}
    for key, value in fault_data.items():
        if key in sensor_names:
            if not isinstance(value, dict) or set(value) - {"noise_std", "drift_per_s", "freeze"}:
                raise ValueError(f"{key} must contain only noise_std, drift_per_s and freeze")
            fault_values[key] = SensorFault(**value)
        elif key == "communication_loss":
            if not isinstance(value, bool):
                raise ValueError("faults.communication_loss must be a boolean")
            fault_values[key] = value
        else:
            fault_values[key] = _number(value, f"faults.{key}")
    return Scenario(
        **{key: _number(data[key], key) for key in ("dt", "duration", "cycle", "inspiration", "target")},
        lung=LungParameters(**lung_values),
        **{key: _number(value, f"pid.{key}") for key, value in pid_data.items()},
        seed=seed,
        faults=FaultConfig(**fault_values),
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
    measured_pressure_cm_h2o: float
    measured_flow_l_s: float
    measured_volume_l: float
    resistance_cm_h2o_s_l: float
    compliance_l_per_cm_h2o: float
    active_faults: str
    controller_command_cm_h2o: float
    actuator_limited: bool


def run(scenario: Scenario, library: Path | None = None) -> list[Sample]:
    """Run a complete simulation, resetting the PID at each phase change."""
    return list(iter_samples(scenario, library))


def iter_samples(scenario: Scenario, library: Path | None = None) -> Iterator[Sample]:
    """Yield samples as the virtual clock advances, preserving controller state."""
    lung = RCLung(scenario.lung)
    n = _steps(scenario.duration, scenario.dt, "duration")
    cycle = _steps(scenario.cycle, scenario.dt, "cycle")
    inspiration = _steps(scenario.inspiration, scenario.dt, "inspiration")
    previous_phase = ""
    measured_pressure = lung.pressure
    pressure_sensor = Sensor(scenario.faults.pressure_sensor, scenario.seed * 3)
    flow_sensor = Sensor(scenario.faults.flow_sensor, scenario.seed * 3 + 1)
    volume_sensor = Sensor(scenario.faults.volume_sensor, scenario.seed * 3 + 2)
    faulted_lung = scenario.faulted_lung()
    fault_start = round(scenario.faults.start_s / scenario.dt)
    fault_end = round(scenario.faults.end_s / scenario.dt) if scenario.faults.end_s is not None else n
    with PID(
        scenario.kp, scenario.ki, scenario.kd, scenario.lung.peep,
        scenario.lung.peep, scenario.maximum_pressure, library,
    ) as pid:
        for index in range(n):
            step_time = index * scenario.dt
            active = fault_start <= index < fault_end
            lung.parameters = faulted_lung if active else scenario.lung
            phase = "inspiration" if index % cycle < inspiration else "expiration"
            if phase != previous_phase:
                pid.reset()
                previous_phase = phase
            setpoint = scenario.target if phase == "inspiration" else scenario.lung.peep
            source = (
                pid.step(setpoint, measured_pressure, scenario.dt)
                if phase == "inspiration"
                else scenario.lung.peep
            )
            command = source
            if active and scenario.faults.actuator_max is not None:
                source = min(source, scenario.faults.actuator_max)
            state = lung.step(source, scenario.dt)
            elapsed = max(0.0, step_time - scenario.faults.start_s)
            measured_pressure = pressure_sensor.measure(state.pressure, elapsed, active)
            measured_flow = flow_sensor.measure(state.flow, elapsed, active)
            measured_volume = volume_sensor.measure(state.volume, elapsed, active)
            yield Sample(
                (index + 1) * scenario.dt, phase, state.pressure, state.flow,
                state.volume, setpoint, source, state.leak_flow,
                measured_pressure, measured_flow, measured_volume,
                lung.parameters.resistance, lung.parameters.compliance,
                ",".join(scenario.faults.labels()) if active else "",
                command, source < command,
            )
