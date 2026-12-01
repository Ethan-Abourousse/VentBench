"""Verification and export tests."""

import csv
from dataclasses import replace
from pathlib import Path

import pytest

from ventbench.reporting.export import write_csv, write_html
from ventbench.simulation import load_scenario, run
from ventbench.verification.analysis import analyze, evaluate, load_thresholds

ROOT = Path(__file__).resolve().parents[1]


def test_actual_simulation_produces_verdicts_and_reports(tmp_path: Path) -> None:
    scenario = load_scenario(ROOT / "scenarios" / "nominal.yaml")
    samples = run(scenario)
    metrics = analyze(samples)
    verdicts = evaluate(metrics, load_thresholds(ROOT / "config" / "thresholds.yaml"))
    assert metrics.completed_breaths == 5
    assert all(v.passed for v in verdicts)
    csv_path, html_path = tmp_path / "samples.csv", tmp_path / "report.html"
    write_csv(csv_path, samples)
    write_html(html_path, scenario, metrics, verdicts, samples)
    with csv_path.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == len(samples)
    assert float(rows[-1]["pressure_cm_h2o"]) == samples[-1].pressure_cm_h2o
    report = html_path.read_text(encoding="utf-8")
    assert "DEMO-001" in report and "PASS" in report
    assert str(samples[-1].pressure_cm_h2o) in report


def test_failure_threshold_and_no_complete_inspiration() -> None:
    samples = run(load_scenario(ROOT / "scenarios" / "nominal.yaml"))
    metrics = analyze(samples)
    verdicts = evaluate(metrics, {
        "max_mean_end_inspiration_error_cm_h2o": 0.0,
        "max_overshoot_cm_h2o": 0.0,
    })
    assert not verdicts[0].passed
    with pytest.raises(ValueError, match="No complete"):
        analyze([replace(samples[0], phase="inspiration")])
