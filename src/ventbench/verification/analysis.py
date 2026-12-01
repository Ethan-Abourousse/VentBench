"""Simple engineering metrics and configurable acceptance checks."""

from dataclasses import dataclass
from math import isfinite, sqrt
from pathlib import Path
from statistics import fmean, pstdev

import yaml

from ventbench.simulation import Sample


@dataclass(frozen=True)
class Metrics:
    """Metrics over complete inspirations in the simulation."""

    completed_breaths: int
    mean_end_inspiration_error_cm_h2o: float
    max_overshoot_cm_h2o: float
    mean_end_inspiration_volume_l: float
    inspiratory_rmse_cm_h2o: float
    inspiratory_error_bias_cm_h2o: float
    inspiratory_error_std_cm_h2o: float
    mean_sensor_error_cm_h2o: float
    mean_rise_time_90_s: float | None
    inspirations_reaching_90: int
    mean_settling_time_5pct_s: float | None
    inspirations_settled: int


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
    points = [sample for breath in completed for sample in breath]
    errors = [sample.pressure_cm_h2o - sample.setpoint_cm_h2o for sample in points]
    rises = []
    settling_times = []
    for breath in completed:
        start = breath[0].pressure_cm_h2o
        target = breath[0].setpoint_cm_h2o
        span = target - start
        if span <= 0:
            continue
        rise = next(
            (sample.time_s - breath[0].time_s for sample in breath
             if sample.pressure_cm_h2o >= start + 0.9 * span),
            None,
        )
        if rise is not None:
            rises.append(rise)
        band = 0.05 * span
        last_outside = max(
            (i for i, sample in enumerate(breath) if abs(sample.pressure_cm_h2o - target) > band),
            default=-1,
        )
        if last_outside + 1 < len(breath):
            settling_times.append(breath[last_outside + 1].time_s - breath[0].time_s)
    return Metrics(
        len(completed),
        sum(abs(s.setpoint_cm_h2o - s.pressure_cm_h2o) for s in ends) / len(ends),
        max(0.0, max(s.pressure_cm_h2o - s.setpoint_cm_h2o for breath in completed for s in breath)),
        sum(s.volume_l for s in ends) / len(ends),
        sqrt(fmean(error * error for error in errors)),
        fmean(errors),
        pstdev(errors),
        fmean(sample.measured_pressure_cm_h2o - sample.pressure_cm_h2o for sample in points),
        fmean(rises) if rises else None,
        len(rises),
        fmean(settling_times) if settling_times else None,
        len(settling_times),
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
