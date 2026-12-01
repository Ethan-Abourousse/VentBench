"""Command-line runner for deterministic simulation and reports."""

import argparse
from pathlib import Path

from ventbench.reporting.export import write_csv, write_html
from ventbench.simulation import load_scenario, run
from ventbench.verification.analysis import analyze, evaluate, load_thresholds


def main() -> int:
    """Run a scenario; return one if any acceptance criterion fails."""
    parser = argparse.ArgumentParser(description="Run an educational VentBench scenario.")
    parser.add_argument("scenario", type=Path)
    parser.add_argument("--thresholds", type=Path, default=Path("config/thresholds.yaml"))
    parser.add_argument("--output", type=Path, default=Path("results"))
    args = parser.parse_args()
    scenario = load_scenario(args.scenario)
    thresholds = load_thresholds(args.thresholds)
    samples = run(scenario)
    metrics = analyze(samples)
    verdicts = evaluate(metrics, thresholds)
    args.output.mkdir(parents=True, exist_ok=True)
    write_csv(args.output / "samples.csv", samples)
    write_html(args.output / "report.html", scenario, metrics, verdicts, samples)
    for verdict in verdicts:
        status = "PASS" if verdict.passed else "FAIL"
        print(f"{verdict.requirement}: {status} ({verdict.metric}={verdict.value:.4f} "
              f"{verdict.operator} {verdict.threshold:.4f})")
    print(f"Reports: {args.output / 'samples.csv'}, {args.output / 'report.html'}")
    return 0 if all(verdict.passed for verdict in verdicts) else 1


if __name__ == "__main__":
    raise SystemExit(main())
