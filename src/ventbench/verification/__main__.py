"""Run the configured VentBench scenario verification suite."""

import argparse
from pathlib import Path

from ventbench.verification.suite import run_suite


def main() -> int:
    """Run verification and return a nonzero status on regression."""
    parser = argparse.ArgumentParser(description="Run the VentBench scenario suite.")
    parser.add_argument("--suite", type=Path, default=Path("config/verification-suite.yaml"))
    parser.add_argument("--output", type=Path, default=Path("results/suite"))
    args = parser.parse_args()
    passed = run_suite(args.suite, args.output)
    print(f"Regression: {'PASS' if passed else 'FAIL'}; results: {args.output / 'suite.json'}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
