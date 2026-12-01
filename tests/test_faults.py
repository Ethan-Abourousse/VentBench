"""Reproducible virtual fault injection and boundary checks."""

from dataclasses import replace
from pathlib import Path

import pytest

from ventbench.communication.schema import Snapshot
from ventbench.fault_injection.faults import FaultConfig, Sensor, SensorFault
from ventbench.simulation import load_scenario, run

ROOT = Path(__file__).resolve().parents[1]


def test_timed_physical_faults_start_and_recover() -> None:
    base = load_scenario(ROOT / "scenarios" / "nominal.yaml")
    faults = FaultConfig(
        start_s=0.5, end_s=1.0, leak_resistance=15,
        resistance_multiplier=2, compliance_multiplier=0.8, actuator_max=12,
    )
    samples = run(replace(base, faults=faults))
    assert samples[49].active_faults == ""
    assert samples[50].active_faults == "leak,obstruction,compliance,actuator_limit"
    assert samples[50].resistance_cm_h2o_s_l == 20
    assert samples[50].compliance_l_per_cm_h2o == pytest.approx(0.04)
    assert samples[50].leak_flow_l_s > 0
    assert all(sample.source_pressure_cm_h2o <= 12 for sample in samples[50:100])
    assert any(sample.actuator_limited for sample in samples[50:100])
    assert all(sample.source_pressure_cm_h2o <= sample.controller_command_cm_h2o for sample in samples)
    assert samples[100].active_faults == ""
    assert samples[100].resistance_cm_h2o_s_l == 10
    assert samples[100].compliance_l_per_cm_h2o == pytest.approx(0.05)
    assert samples[100].leak_flow_l_s == 0
    snapshot = Snapshot.from_simulation(samples[50], base)
    assert snapshot.resistance == 20 and snapshot.compliance == pytest.approx(0.04)


def test_seeded_sensor_noise_drift_and_freeze_affect_measurements_and_control() -> None:
    base = load_scenario(ROOT / "scenarios" / "nominal.yaml")
    faults = FaultConfig(
        start_s=0.5, end_s=1.0,
        pressure_sensor=SensorFault(noise_std=0.1, drift_per_s=2.0, freeze=True),
        flow_sensor=SensorFault(noise_std=0.1, drift_per_s=0.2),
        volume_sensor=SensorFault(freeze=True),
    )
    scenario = replace(base, seed=42, faults=faults)
    samples = run(scenario)
    assert samples == run(scenario)
    assert samples != run(replace(scenario, seed=43))
    assert samples[49].measured_pressure_cm_h2o == samples[49].pressure_cm_h2o
    assert len({sample.measured_pressure_cm_h2o for sample in samples[50:100]}) == 1
    assert len({sample.measured_volume_l for sample in samples[50:100]}) == 1
    assert samples[80].measured_flow_l_s != samples[80].flow_l_s
    assert samples[100].measured_pressure_cm_h2o == samples[100].pressure_cm_h2o
    snapshot = Snapshot.from_simulation(samples[80], scenario)
    assert snapshot.pressure_cm_h2o == samples[80].measured_pressure_cm_h2o
    assert snapshot.volume_l == samples[80].measured_volume_l
    nominal = run(base)
    assert samples[90].source_pressure_cm_h2o != nominal[90].source_pressure_cm_h2o


def test_sensor_drift_and_freeze_reset() -> None:
    sensor = Sensor(SensorFault(drift_per_s=0.5), seed=1)
    assert sensor.measure(2.0, elapsed_s=2.0, active=True) == 3.0
    assert sensor.measure(2.0, elapsed_s=3.0, active=False) == 2.0
    frozen = Sensor(SensorFault(freeze=True), seed=1)
    assert frozen.measure(2.0, elapsed_s=0.0, active=True) == 2.0
    assert frozen.measure(5.0, elapsed_s=1.0, active=True) == 2.0
    assert frozen.measure(5.0, elapsed_s=2.0, active=False) == 5.0
    assert frozen.measure(7.0, elapsed_s=0.0, active=True) == 7.0


def test_invalid_faults_and_unstable_fault_timestep_are_rejected() -> None:
    base = load_scenario(ROOT / "scenarios" / "nominal.yaml")
    with pytest.raises(ValueError, match="noise_std"):
        SensorFault(noise_std=-1)
    with pytest.raises(ValueError, match="fault end"):
        replace(base, faults=FaultConfig(start_s=1, end_s=21))
    with pytest.raises(ValueError, match="whole number"):
        replace(base, faults=FaultConfig(start_s=0.505))
    with pytest.raises(ValueError, match="actuator_max"):
        replace(base, faults=FaultConfig(actuator_max=4))
    with pytest.raises(ValueError, match="effective RC"):
        replace(base, faults=FaultConfig(compliance_multiplier=0.01))


def test_yaml_fault_configuration_and_invalid_keys(tmp_path: Path) -> None:
    text = (ROOT / "scenarios" / "nominal.yaml").read_text(encoding="utf-8")
    path = tmp_path / "fault.yaml"
    path.write_text(text + "\nseed: 9\nfaults:\n  pressure_sensor:\n    noise_std: 0.1\n", encoding="utf-8")
    scenario = load_scenario(path)
    assert scenario.seed == 9
    assert scenario.faults.pressure_sensor.noise_std == 0.1
    path.write_text(text + "\nfaults:\n  unknown: 2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unknown fault keys"):
        load_scenario(path)
    path.write_text(text + "\nfaults:\n  1: 2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="fault keys must be strings"):
        load_scenario(path)
