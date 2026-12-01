"""End-to-end scenario suite and regression verdict tests."""

import json
from pathlib import Path

import pytest
import yaml

from ventbench.verification.suite import run_suite

ROOT = Path(__file__).resolve().parents[1]


def test_scenario_suite_persists_traceable_expected_and_actual_results(tmp_path: Path) -> None:
    assert run_suite(ROOT / "config" / "verification-suite.yaml", tmp_path)
    data = json.loads((tmp_path / "suite.json").read_text(encoding="utf-8"))
    assert data["regression_passed"]
    assert len(data["cases"]) == 7
    nominal = next(case for case in data["cases"] if case["id"] == "nominal")
    assert nominal["metrics"]["mean_end_inspiration_error_cm_h2o"] == pytest.approx(0.8828, abs=1e-4)
    actuator = next(case for case in data["cases"] if case["id"] == "actuator_fault")
    assert actuator["metrics"]["mean_end_inspiration_error_cm_h2o"] == pytest.approx(4.0673, abs=1e-4)
    assert actuator["expected"]["DEMO-001"] == "FAIL"
    assert actuator["regression_passed"]
    assert actuator["verdicts"][0]["passed"] is False
    assert actuator["configuration"]["faults"]["actuator_max"] == 9
    assert (tmp_path / "actuator_fault" / "samples.csv").exists()
    assert (tmp_path / "actuator_fault" / "report.html").exists()


def test_unexpected_verdict_is_reported_as_regression(tmp_path: Path) -> None:
    manifest = tmp_path / "suite.yaml"
    manifest.write_text(yaml.safe_dump({
        "thresholds": str(ROOT / "config" / "thresholds.yaml"),
        "cases": [{
            "id": "actuator", "scenario": str(ROOT / "scenarios" / "actuator_fault.yaml"),
            "expected": {"DEMO-001": "PASS", "DEMO-002": "PASS"},
        }],
    }), encoding="utf-8")
    output = tmp_path / "out"
    assert not run_suite(manifest, output)
    result = json.loads((output / "suite.json").read_text(encoding="utf-8"))
    assert not result["regression_passed"]
    assert not result["cases"][0]["regression_passed"]
