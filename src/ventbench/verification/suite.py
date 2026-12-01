"""Reproducible, traceable multi-scenario verification suite."""

import json
import re
from dataclasses import asdict
from pathlib import Path

import yaml

from ventbench.reporting.export import write_csv, write_html
from ventbench.simulation import load_scenario, run
from ventbench.verification.analysis import analyze, evaluate, load_thresholds


def run_suite(manifest: Path, output: Path) -> bool:
    """Run each configured case and persist data, verdicts and regression results."""
    with manifest.open(encoding="utf-8") as file:
        data = yaml.safe_load(file)
    if not isinstance(data, dict) or set(data) != {"thresholds", "cases"}:
        raise ValueError("suite must contain exactly thresholds and cases")
    if not isinstance(data["thresholds"], str) or not data["thresholds"]:
        raise ValueError("suite thresholds must be a path")
    cases = data["cases"]
    if not isinstance(cases, list) or not cases:
        raise ValueError("suite cases must be a nonempty list")
    thresholds = load_thresholds(manifest.parent / data["thresholds"])
    results = []
    seen: set[str] = set()
    for case in cases:
        if not isinstance(case, dict) or set(case) != {"id", "scenario", "expected"}:
            raise ValueError("each case must contain exactly id, scenario and expected")
        name, path, expected = case["id"], case["scenario"], case["expected"]
        if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9_-]+", name) or name in seen:
            raise ValueError("case ids must be unique and contain only letters, digits, _ or -")
        if not isinstance(path, str) or not path:
            raise ValueError(f"{name}: scenario must be a path")
        if not isinstance(expected, dict) or not expected or any(
            not isinstance(key, str) or value not in ("PASS", "FAIL")
            for key, value in expected.items()
        ):
            raise ValueError(f"{name}: expected must map requirement IDs to PASS or FAIL")
        seen.add(name)
        scenario = load_scenario(manifest.parent / path)
        samples = run(scenario)
        metrics = analyze(samples)
        verdicts = evaluate(metrics, thresholds)
        actual = {v.requirement: "PASS" if v.passed else "FAIL" for v in verdicts}
        if set(expected) != set(actual):
            raise ValueError(f"{name}: expected requirement IDs must match {sorted(actual)}")
        case_dir = output / name
        case_dir.mkdir(parents=True, exist_ok=True)
        write_csv(case_dir / "samples.csv", samples)
        write_html(case_dir / "report.html", scenario, metrics, verdicts, samples)
        results.append({
            "id": name, "scenario": path, "configuration": asdict(scenario),
            "thresholds": thresholds, "metrics": asdict(metrics),
            "verdicts": [asdict(verdict) for verdict in verdicts],
            "expected": expected, "regression_passed": actual == expected,
        })
    output.mkdir(parents=True, exist_ok=True)
    (output / "suite.json").write_text(json.dumps({
        "educational_only": True, "cases": results,
        "regression_passed": all(result["regression_passed"] for result in results),
    }, indent=2) + "\n", encoding="utf-8")
    return all(result["regression_passed"] for result in results)
