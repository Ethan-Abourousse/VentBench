"""Loopback SNMP acquisition and automated verification pipeline."""

import argparse
import asyncio
import csv
import json
import sys
from dataclasses import asdict, dataclass
from math import isfinite
from pathlib import Path

from ventbench.communication.agent import VirtualAgent
from ventbench.communication.client import (
    AcquiredMeasurement,
    SnmpError,
    SnmpVentilatorDevice,
)
from ventbench.communication.live import stream_simulation
from ventbench.communication.schema import (
    ADAPTERS,
    Snapshot,
    SnapshotAdapter,
    VirtualVentilatorAdapter,
)
from ventbench.models.profiles import RespiratoryProfile, apply_profile, load_profiles
from ventbench.reporting.export import write_html
from ventbench.signal_processing.flow import assess_transitions, detect_phases
from ventbench.simulation import Sample, Scenario, load_scenario
from ventbench.verification.analysis import (
    Metrics,
    Verdict,
    analyze,
    evaluate,
    load_thresholds,
)


@dataclass(frozen=True)
class SnmpVerificationResult:
    """Verification verdicts and quality evidence from live SNMP reads."""

    device: str
    acquisitions: int
    communication_errors: tuple[str, ...]
    recoveries: int
    mean_acquisition_interval_s: float | None
    transitions: dict[str, int | float | None]
    analysis_error: str | None
    verdicts: tuple[Verdict, ...]
    passed: bool


async def run_snmp_verification(
    scenario: Scenario,
    thresholds: dict[str, float],
    output: Path,
    adapter: SnapshotAdapter | None = None,
    *,
    port: int = 0,
    step_period_s: float | None = None,
    acquisition_period_s: float | None = None,
    stale_after_s: float = 1.0,
    flow_threshold_l_s: float = 0.03,
    profile: RespiratoryProfile | None = None,
) -> SnmpVerificationResult:
    """Stream a synthetic scenario, acquire it over loopback SNMP and report.

    Only device-reported signals are evaluated; unavailable ground-truth sensor
    error is explicitly not inferred from the SNMP stream.
    """
    selected_scenario = apply_profile(scenario, profile) if profile else scenario
    device_adapter = adapter or VirtualVentilatorAdapter()
    step_period = selected_scenario.dt if step_period_s is None else step_period_s
    acquisition_period = step_period if acquisition_period_s is None else acquisition_period_s
    for value, name in (
        (step_period, "step_period_s"),
        (acquisition_period, "acquisition_period_s"),
        (stale_after_s, "stale_after_s"),
        (flow_threshold_l_s, "flow_threshold_l_s"),
    ):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be finite and positive")

    agent = VirtualAgent(Snapshot.initial(selected_scenario), device_adapter)
    await agent.start(port)
    device = SnmpVentilatorDevice(
        agent.port, device_adapter, stale_after_s=stale_after_s
    )
    records: list[AcquiredMeasurement] = []
    errors: list[str] = []
    was_interrupted = False
    recoveries = 0
    stream_task: asyncio.Task[object] | None = None
    try:
        try:
            records.append(await device.acquire())
        except SnmpError as exc:
            errors.append(str(exc))
            was_interrupted = True
        stream_task = asyncio.create_task(
            stream_simulation(selected_scenario, agent, step_period_s=step_period)
        )
        while not stream_task.done():
            await asyncio.sleep(acquisition_period)
            try:
                record = await device.acquire()
            except SnmpError as exc:
                errors.append(str(exc))
                was_interrupted = True
            else:
                if was_interrupted:
                    recoveries += 1
                    was_interrupted = False
                records.append(record)
        await stream_task
        try:
            record = await device.acquire()
        except SnmpError as exc:
            errors.append(str(exc))
        else:
            if was_interrupted:
                recoveries += 1
            records.append(record)
    finally:
        if stream_task is not None and not stream_task.done():
            stream_task.cancel()
            try:
                await stream_task
            except asyncio.CancelledError:
                pass
        agent.close()

    samples = [_sample_from_snapshot(record.snapshot) for record in records]
    metrics: Metrics | None = None
    verdicts: list[Verdict] = []
    analysis_error: str | None = None
    inspiration_seen = False
    has_complete_breath = False
    for sample in samples:
        inspiration_seen = inspiration_seen or sample.phase == "inspiration"
        if sample.phase == "expiration" and inspiration_seen:
            has_complete_breath = True
            break
    if not has_complete_breath:
        analysis_error = "No complete inspiration followed by expiration was acquired."
    else:
        metrics = analyze(samples)
        verdicts = evaluate(metrics, thresholds)

    filtered, detected = detect_phases(
        (record.snapshot.flow_l_s for record in records), flow_threshold_l_s
    )
    reference = [record.snapshot.phase for record in records]
    assessment = assess_transitions(reference, detected, max_delay=1)
    intervals = [
        current.acquired_at_s - previous.acquired_at_s
        for previous, current in zip(records, records[1:])
    ]
    mean_interval = sum(intervals) / len(intervals) if intervals else None
    transitions = asdict(assessment)
    transitions["classified_samples"] = sum(phase != "unknown" for phase in filtered)
    passed = bool(
        records
        and metrics is not None
        and verdicts
        and all(verdict.passed for verdict in verdicts)
        and assessment.missed == 0
        and assessment.extra == 0
    )
    result = SnmpVerificationResult(
        device_adapter.model_name,
        len(records),
        tuple(errors),
        recoveries,
        mean_interval,
        transitions,
        analysis_error,
        tuple(verdicts),
        passed,
    )
    _write_pipeline_artifacts(
        output, selected_scenario, records, samples, metrics, verdicts, result, thresholds
    )
    return result


def _sample_from_snapshot(snapshot: Snapshot) -> Sample:
    """Represent measured-only SNMP fields in the established report schema."""
    return Sample(
        snapshot.time_s,
        snapshot.phase,
        snapshot.pressure_cm_h2o,
        snapshot.flow_l_s,
        snapshot.volume_l,
        snapshot.setpoint_cm_h2o,
        snapshot.pressure_cm_h2o,
        0.0,
        snapshot.pressure_cm_h2o,
        snapshot.flow_l_s,
        snapshot.volume_l,
        snapshot.resistance,
        snapshot.compliance,
        "",
        snapshot.setpoint_cm_h2o,
        False,
    )


def _write_pipeline_artifacts(
    output: Path,
    scenario: Scenario,
    records: list[AcquiredMeasurement],
    samples: list[Sample],
    metrics: Metrics | None,
    verdicts: list[Verdict],
    result: SnmpVerificationResult,
    thresholds: dict[str, float],
) -> None:
    """Persist acquired data and explicit pipeline quality and verdict data."""
    output.mkdir(parents=True, exist_ok=True)
    sample_columns = (
        "acquired_at_s",
        "simulation_time_s",
        "pressure_cm_h2o",
        "flow_l_s",
        "volume_l",
        "setpoint_cm_h2o",
        "phase",
        "resistance",
        "compliance",
        "peep",
        "device",
    )
    with (output / "acquired-samples.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=sample_columns)
        writer.writeheader()
        writer.writerows({
            "acquired_at_s": record.acquired_at_s,
            "simulation_time_s": record.snapshot.time_s,
            "pressure_cm_h2o": record.snapshot.pressure_cm_h2o,
            "flow_l_s": record.snapshot.flow_l_s,
            "volume_l": record.snapshot.volume_l,
            "setpoint_cm_h2o": record.snapshot.setpoint_cm_h2o,
            "phase": record.snapshot.phase,
            "resistance": record.snapshot.resistance,
            "compliance": record.snapshot.compliance,
            "peep": record.snapshot.peep,
            "device": result.device,
        } for record in records)
    with (output / "acquisition-timing.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=("acquired_at_s", "simulation_time_s", "device"))
        writer.writeheader()
        writer.writerows({
            "acquired_at_s": record.acquired_at_s,
            "simulation_time_s": record.snapshot.time_s,
            "device": result.device,
        } for record in records)
    html_report = output / "verification-report.html"
    if metrics is not None:
        write_html(
            html_report,
            scenario,
            metrics,
            verdicts,
            samples,
            note=(
                "Metrics use SNMP-reported values only. The mean sensor-error value "
                "is a zero placeholder because simulation ground truth is unavailable "
                "through SNMP; do not interpret it as measured accuracy."
            ),
            sample_fields=(
                "time_s",
                "measured_pressure_cm_h2o",
                "measured_flow_l_s",
                "measured_volume_l",
                "setpoint_cm_h2o",
                "phase",
                "resistance_cm_h2o_s_l",
                "compliance_l_per_cm_h2o",
            ),
        )
    elif html_report.exists():
        html_report.unlink()
    data = {
        "educational_only": True,
        "device": result.device,
        "acquisitions": result.acquisitions,
        "communication_errors": result.communication_errors,
        "recoveries": result.recoveries,
        "mean_acquisition_interval_s": result.mean_acquisition_interval_s,
        "transitions": result.transitions,
        "analysis_error": result.analysis_error,
        "thresholds": thresholds,
        "metrics": asdict(metrics) if metrics is not None else None,
        "verdicts": [asdict(verdict) for verdict in verdicts],
        "passed": result.passed,
        "measurement_note": (
            "Metrics use device-reported measurements only. SNMP does not expose "
            "simulation ground truth, so sensor error is not inferred."
        ),
    }
    (output / "verification.json").write_text(
        json.dumps(data, indent=2) + "\n", encoding="utf-8"
    )


def main() -> None:
    """Run the local SNMP-driven synthetic verification pipeline."""
    parser = argparse.ArgumentParser(description="Live loopback SNMP verification demo.")
    parser.add_argument("scenario", type=Path)
    parser.add_argument("--output", type=Path, default=Path("results/snmp-verification"))
    parser.add_argument("--thresholds", type=Path, default=Path("config/thresholds.yaml"))
    parser.add_argument("--adapter", choices=tuple(ADAPTERS), default="ventbench-standard")
    parser.add_argument("--profile", help="Optional synthetic profile name.")
    parser.add_argument(
        "--profiles", type=Path, default=Path("config/respiratory-profiles.yaml")
    )
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--step-period", type=float)
    parser.add_argument("--acquisition-period", type=float)
    parser.add_argument("--stale-after", type=float, default=1.0)
    parser.add_argument("--flow-threshold", type=float, default=0.03)
    args = parser.parse_args()

    scenario = load_scenario(args.scenario)
    selected_profile = None
    if args.profile:
        profiles = load_profiles(args.profiles)
        try:
            selected_profile = profiles[args.profile]
        except KeyError as exc:
            raise ValueError(f"Unknown synthetic respiratory profile: {args.profile}") from exc
    result = asyncio.run(run_snmp_verification(
        scenario,
        load_thresholds(args.thresholds),
        args.output,
        adapter=ADAPTERS[args.adapter](),
        port=args.port,
        step_period_s=args.step_period,
        acquisition_period_s=args.acquisition_period,
        stale_after_s=args.stale_after,
        flow_threshold_l_s=args.flow_threshold,
        profile=selected_profile,
    ))
    print(json.dumps(asdict(result), indent=2))
    if not result.passed:
        sys.exit(1)


if __name__ == "__main__":
    main()
