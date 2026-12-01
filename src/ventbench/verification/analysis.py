"""Simple engineering metrics and configurable acceptance checks."""

from dataclasses import dataclass
from math import isfinite
from pathlib import Path

import yaml

from ventbench.simulation import Sample


@dataclass(frozen=True)
class Metrics:
    """Metrics over complete inspirations in the simulation."""

    completed_breaths: int
    mean_end_inspiration_error_cm_h2o: float
    max_overshoot_cm_h2o: float
    mean_end_inspiration_volume_l: float


@dataclass(frozen=True)
class Verdict:
    """A synthetic acceptance result, linked to a requirement."""

    requirement: str
    metric: str
    value: float
    operator: str
    threshold: float
    passed: bool


def analyze(samples: list[Sample]) -> Metrics:
    """Calculate metrics for inspirations followed by an expiration."""
    completed: list[list[Sample]] = []
    current: list[Sample] = []
    for sample in samples:
        if sample.phase == "inspiration":
            current.append(sample)
        elif sample.phase == "expiration":
            if current:
                completed.append(current)
                current = []
        else:
            raise ValueError(f"Unknown phase: {sample.phase}")
    if not completed:
        raise ValueError("No complete inspiration followed by expiration")
    ends = [breath[-1] for breath in completed]
    return Metrics(
        len(completed),
        sum(abs(s.setpoint_cm_h2o - s.pressure_cm_h2o) for s in ends) / len(ends),
        max(0.0, max(s.pressure_cm_h2o - s.setpoint_cm_h2o for breath in completed for s in breath)),
        sum(s.volume_l for s in ends) / len(ends),
    )


def load_thresholds(path: Path) -> dict[str, float]:
    """Read explicit, nonnegative synthetic thresholds from YAML."""
    with path.open(encoding="utf-8") as file:
        data = yaml.safe_load(file)
    keys = {"max_mean_end_inspiration_error_cm_h2o", "max_overshoot_cm_h2o"}
    if not isinstance(data, dict) or set(data) != keys:
        raise ValueError(f"threshold keys must be exactly {sorted(keys)}")
    result = {}
    for key, value in data.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{key} must be a nonnegative finite number")
        if not isfinite(value) or value < 0:
            raise ValueError(f"{key} must be a nonnegative finite number")
        result[key] = float(value)
    return result


def evaluate(metrics: Metrics, thresholds: dict[str, float]) -> list[Verdict]:
    """Evaluate the two documented demonstration requirements."""
    error_limit = thresholds["max_mean_end_inspiration_error_cm_h2o"]
    overshoot_limit = thresholds["max_overshoot_cm_h2o"]
    return [
        Verdict("DEMO-001", "mean_end_inspiration_error_cm_h2o",
                metrics.mean_end_inspiration_error_cm_h2o, "<=", error_limit,
                metrics.mean_end_inspiration_error_cm_h2o <= error_limit),
        Verdict("DEMO-002", "max_overshoot_cm_h2o", metrics.max_overshoot_cm_h2o,
                "<=", overshoot_limit, metrics.max_overshoot_cm_h2o <= overshoot_limit),
    ]
