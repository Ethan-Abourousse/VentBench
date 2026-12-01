"""Live SNMP verification pipeline integration tests."""

import asyncio
import csv
import json
from dataclasses import replace
from pathlib import Path

from ventbench.fault_injection.faults import FaultConfig
from ventbench.communication.schema import CompactVentilatorAdapter
from ventbench.models.profiles import apply_profile, load_profiles
from ventbench.simulation import load_scenario
from ventbench.verification.analysis import load_thresholds
from ventbench.verification.snmp_pipeline import run_snmp_verification

ROOT = Path(__file__).resolve().parents[1]


def test_live_pipeline_acquires_verifies_and_recovers_after_interruption(tmp_path: Path) -> None:
    scenario = load_scenario(ROOT / "scenarios" / "nominal.yaml")
    scenario = replace(
        scenario,
        duration=2.0,
        cycle=1.0,
        inspiration=0.4,
        faults=FaultConfig(
            start_s=0.6,
            end_s=0.8,
            communication_loss=True,
        ),
    )
    profiles = load_profiles(ROOT / "config" / "respiratory-profiles.yaml")
    scenario = apply_profile(scenario, profiles["nominal"])

    result = asyncio.run(run_snmp_verification(
        scenario,
        load_thresholds(ROOT / "config" / "thresholds.yaml"),
        tmp_path,
        step_period_s=0.01,
        acquisition_period_s=0.03,
        stale_after_s=1.0,
        flow_threshold_l_s=0.03,
    ))

    report = json.loads((tmp_path / "verification.json").read_text(encoding="utf-8"))
    assert result.device == "ventbench-standard"
    assert result.acquisitions > 10
    assert result.mean_acquisition_interval_s is not None
    assert result.mean_acquisition_interval_s > 0
    assert result.communication_errors
    assert result.recoveries >= 1
    assert report["measurement_note"].startswith("Metrics use device-reported")
    assert (tmp_path / "acquired-samples.csv").exists()
    assert (tmp_path / "acquisition-timing.csv").exists()
    assert (tmp_path / "verification-report.html").exists()
    with (tmp_path / "acquired-samples.csv").open(newline="", encoding="utf-8") as file:
        headers = next(csv.reader(file))
    assert "acquired_at_s" in headers
    assert "pressure_cm_h2o" in headers
    assert "source_pressure_cm_h2o" not in headers
    with (tmp_path / "acquisition-timing.csv").open(newline="", encoding="utf-8") as file:
        timing_rows = list(csv.DictReader(file))
    assert len(timing_rows) == result.acquisitions
    assert float(timing_rows[-1]["acquired_at_s"]) > float(timing_rows[0]["acquired_at_s"])
    html = (tmp_path / "verification-report.html").read_text(encoding="utf-8")
    assert "do not interpret it as measured accuracy" in html
    assert "source_pressure_cm_h2o" not in html


def test_live_pipeline_uses_alternate_device_adapter(tmp_path: Path) -> None:
    scenario = load_scenario(ROOT / "scenarios" / "nominal.yaml")
    scenario = replace(scenario, duration=2.0, cycle=1.0, inspiration=0.4)
    result = asyncio.run(run_snmp_verification(
        scenario,
        load_thresholds(ROOT / "config" / "thresholds.yaml"),
        tmp_path,
        adapter=CompactVentilatorAdapter(),
        step_period_s=0.01,
        acquisition_period_s=0.03,
    ))
    report = json.loads((tmp_path / "verification.json").read_text(encoding="utf-8"))
    assert result.device == "ventbench-compact"
    assert report["device"] == "ventbench-compact"


def test_incomplete_capture_is_failed_and_removes_stale_html(tmp_path: Path) -> None:
    scenario = load_scenario(ROOT / "scenarios" / "nominal.yaml")
    scenario = replace(scenario, duration=0.1)
    stale_report = tmp_path / "verification-report.html"
    stale_report.write_text("stale report", encoding="utf-8")
    result = asyncio.run(run_snmp_verification(
        scenario,
        load_thresholds(ROOT / "config" / "thresholds.yaml"),
        tmp_path,
        step_period_s=0.001,
        acquisition_period_s=0.003,
    ))

    report = json.loads((tmp_path / "verification.json").read_text(encoding="utf-8"))
    assert not result.passed
    assert result.analysis_error is not None
    assert report["metrics"] is None
    assert not stale_report.exists()
