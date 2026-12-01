"""Local educational dashboard for VentBench."""

import asyncio
import tempfile
from dataclasses import asdict, replace
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

from ventbench.reporting.export import write_csv, write_html
from ventbench.communication.schema import ADAPTERS
from ventbench.models.profiles import apply_profile, load_profiles
from ventbench.signal_processing.flow import assess_transitions, detect_phases, moving_average
from ventbench.simulation import Sample, load_scenario, run
from ventbench.verification.analysis import analyze, evaluate, load_thresholds
from ventbench.verification.snmp_pipeline import run_snmp_verification

ROOT = Path(__file__).resolve().parents[1]
st.set_page_config(page_title="VentBench", layout="wide")
st.title("VentBench")
st.warning(
    "Educational simulation only. Parameters and thresholds are synthetic; "
    "not for clinical use or real medical devices."
)
scenario_name = st.sidebar.selectbox(
    "Scenario", ["nominal", "boundary", "leak", "obstruction", "sensor_fault", "actuator_fault", "dynamic_lung"]
)
base = load_scenario(ROOT / "scenarios" / f"{scenario_name}.yaml")
profiles = load_profiles(ROOT / "config" / "respiratory-profiles.yaml")
profile_name = st.sidebar.selectbox(
    "Synthetic respiratory profile",
    ["Scenario settings", *profiles],
    help="Profiles are configurable software-only examples, not patient categories.",
)
if profile_name != "Scenario settings":
    base = apply_profile(base, profiles[profile_name])
device_name = st.sidebar.selectbox("Virtual SNMP device", tuple(ADAPTERS))
resistance = st.sidebar.number_input(
    "Resistance (cmH2O s/L)", min_value=0.1, value=base.lung.resistance, step=1.0
)
compliance = st.sidebar.number_input(
    "Compliance (L/cmH2O)", min_value=0.001, value=base.lung.compliance, step=0.005, format="%.3f"
)
target = st.sidebar.number_input(
    "Inspiratory target (cmH2O)", min_value=base.lung.peep + 0.1,
    max_value=base.maximum_pressure, value=base.target, step=1.0
)
seed = st.sidebar.number_input("Random seed", value=base.seed, step=1)

try:
    scenario = replace(
        base, lung=replace(base.lung, resistance=resistance, compliance=compliance),
        target=target, seed=seed,
    )
    samples = run(scenario)
    baseline = run(load_scenario(ROOT / "scenarios" / "nominal.yaml"))
    metrics = analyze(samples)
    baseline_metrics = analyze(baseline)
    verdicts = evaluate(metrics, load_thresholds(ROOT / "config" / "thresholds.yaml"))
except (ValueError, RuntimeError, OSError) as exc:
    st.error(f"Cannot run simulation: {exc}")
    st.stop()

st.caption(
    f"Scenario: {scenario_name}; profile: {profile_name}; virtual device: {device_name}. "
    "All respiratory profiles and device mappings are synthetic."
)
cols = st.columns(3)
cols[0].metric("Complete inspirations", metrics.completed_breaths)
cols[1].metric("Mean end-inspiration error", f"{metrics.mean_end_inspiration_error_cm_h2o:.2f} cmH2O")
cols[2].metric("Mean end-inspiration volume", f"{metrics.mean_end_inspiration_volume_l:.3f} L")
if st.button("Run live SNMP verification"):
    with tempfile.TemporaryDirectory() as directory:
        output = Path(directory)
        try:
            live_result = asyncio.run(run_snmp_verification(
                scenario,
                load_thresholds(ROOT / "config" / "thresholds.yaml"),
                output,
                adapter=ADAPTERS[device_name](),
            ))
        except (ValueError, RuntimeError, OSError) as exc:
            st.error(f"Live verification failed: {exc}")
        else:
            st.subheader("Live SNMP verification")
            st.write(
                f"Result: {'PASS' if live_result.passed else 'FAIL'}; "
                f"{live_result.acquisitions} acquisitions; "
                f"{len(live_result.communication_errors)} communication errors; "
                f"{live_result.recoveries} recoveries."
            )
            st.json(asdict(live_result))
            st.download_button(
                "Download live verification JSON",
                (output / "verification.json").read_bytes(),
                "verification.json",
                "application/json",
            )
            st.download_button(
                "Download SNMP acquisition CSV",
                (output / "acquired-samples.csv").read_bytes(),
                "acquired-samples.csv",
                "text/csv",
            )
            if (output / "verification-report.html").exists():
                st.download_button(
                    "Download live verification HTML",
                    (output / "verification-report.html").read_bytes(),
                    "verification-report.html",
                    "text/html",
                )
st.subheader("Comparison with default nominal scenario")
st.caption(
    "Shading marks the configured injection interval, not an automatically detected alarm. "
    "Physical values and synthetic sensor measurements are shown separately."
)


def mark_fault_interval(figure: go.Figure) -> None:
    """Shade the interval for explicitly configured faults."""
    if scenario.faults.labels():
        figure.add_vrect(
            x0=scenario.faults.start_s,
            x1=scenario.faults.end_s if scenario.faults.end_s is not None else scenario.duration,
            fillcolor="red", opacity=0.1, line_width=0,
        )


def chart(label: str, field: str, measured: str, selected: list[Sample], reference: list[Sample]) -> None:
    """Plot selected and reference signals on the same virtual clock."""
    figure = go.Figure()
    for name, data in [("Selected", selected), ("Default nominal", reference)]:
        figure.add_scatter(
            x=[sample.time_s for sample in data],
            y=[getattr(sample, field) for sample in data],
            name=name,
            mode="lines",
        )
    figure.add_scatter(
        x=[sample.time_s for sample in selected],
        y=[getattr(sample, measured) for sample in selected],
        name="Selected sensor", mode="lines", line={"dash": "dot"},
    )
    mark_fault_interval(figure)
    figure.update_layout(title=label, xaxis_title="Time (s)", yaxis_title=label)
    st.plotly_chart(figure, width="stretch")


chart("Alveolar pressure (cmH2O)", "pressure_cm_h2o", "measured_pressure_cm_h2o", samples, baseline)
filtered_flow = moving_average((sample.measured_flow_l_s for sample in samples), window=5)
_, transitions = detect_phases(filtered_flow, threshold=0.02)
transition_assessment = assess_transitions([sample.phase for sample in samples], transitions, max_delay=10)
flow_figure = go.Figure()
for label, data in [("Selected", samples), ("Default nominal", baseline)]:
    flow_figure.add_scatter(
        x=[sample.time_s for sample in data],
        y=[sample.flow_l_s for sample in data],
        name=label, mode="lines",
    )
flow_figure.add_scatter(
    x=[sample.time_s for sample in samples],
    y=[sample.measured_flow_l_s for sample in samples],
    name="Selected sensor", mode="lines", line={"dash": "dot"},
)
flow_figure.add_scatter(
    x=[sample.time_s for sample in samples], y=filtered_flow,
    name="Selected, filtered", mode="lines",
)
flow_figure.add_scatter(
    x=[samples[event.index].time_s for event in transitions],
    y=[filtered_flow[event.index] for event in transitions],
    text=[event.phase for event in transitions],
    name="Detected sign transitions", mode="markers",
    marker={"size": 8, "symbol": "x"},
)
flow_figure.update_layout(title="Circuit flow (L/s)", xaxis_title="Time (s)", yaxis_title="Flow (L/s)")
mark_fault_interval(flow_figure)
st.plotly_chart(flow_figure, width="stretch")
st.caption(
    "Flow sign inferred with a five-sample causal mean and ±0.02 L/s hysteresis; "
    "markers indicate sign changes, not clinically validated phase detection."
)
st.write(
    "Flow-sign transitions versus simulated phase ground truth (within 10 samples): "
    f"{transition_assessment.matched}/{transition_assessment.expected} matched, "
    f"{transition_assessment.missed} missed, {transition_assessment.extra} extra."
)
chart("Volume above rest (L)", "volume_l", "measured_volume_l", samples, baseline)
actuator_figure = go.Figure()
for label, field in [
    ("Controller command", "controller_command_cm_h2o"),
    ("Applied source pressure", "source_pressure_cm_h2o"),
]:
    actuator_figure.add_scatter(
        x=[sample.time_s for sample in samples],
        y=[getattr(sample, field) for sample in samples],
        name=label, mode="lines",
    )
mark_fault_interval(actuator_figure)
actuator_figure.update_layout(
    title="Actuator command and applied source pressure",
    xaxis_title="Time (s)", yaxis_title="Pressure (cmH2O)",
)
st.plotly_chart(actuator_figure, width="stretch")
st.subheader("Performance and injected faults")
st.write(
    f"Timed injected faults: {', '.join(scenario.faults.labels()) or 'none'}; seed: {scenario.seed}."
)
st.dataframe([
    {"Metric": "Inspiratory RMSE (cmH2O)", "Selected": metrics.inspiratory_rmse_cm_h2o,
     "Default nominal": baseline_metrics.inspiratory_rmse_cm_h2o},
    {"Metric": "Inspiratory pressure bias (cmH2O)", "Selected": metrics.inspiratory_error_bias_cm_h2o,
     "Default nominal": baseline_metrics.inspiratory_error_bias_cm_h2o},
    {"Metric": "Mean pressure sensor error (cmH2O)", "Selected": metrics.mean_sensor_error_cm_h2o,
     "Default nominal": baseline_metrics.mean_sensor_error_cm_h2o},
    {"Metric": "Mean rise time to 90% (s)", "Selected": metrics.mean_rise_time_90_s,
     "Default nominal": baseline_metrics.mean_rise_time_90_s},
    {"Metric": "Mean finite-window settling time (s)", "Selected": metrics.mean_settling_time_5pct_s,
     "Default nominal": baseline_metrics.mean_settling_time_5pct_s},
])
st.caption(
    f"Selected: {metrics.inspirations_reaching_90}/{metrics.completed_breaths} inspirations reached 90%; "
    f"{metrics.inspirations_settled}/{metrics.completed_breaths} settled within the observed window. "
    "These finite-window metrics do not prove closed-loop stability."
)
st.write(f"Downstream actuator-limited samples: {sum(sample.actuator_limited for sample in samples)}.")
st.subheader("Synthetic acceptance criteria")
for verdict in verdicts:
    st.write(
        f"{verdict.requirement}: {'PASS' if verdict.passed else 'FAIL'} — "
        f"{verdict.metric}: {verdict.value:.3f} {verdict.operator} {verdict.threshold:.3f}"
    )
with tempfile.TemporaryDirectory() as directory:
    csv_path = Path(directory) / "samples.csv"
    html_path = Path(directory) / "report.html"
    write_csv(csv_path, samples)
    write_html(html_path, scenario, metrics, verdicts, samples)
    st.download_button("Download CSV", csv_path.read_bytes(), "samples.csv", "text/csv")
    st.download_button("Download HTML report", html_path.read_bytes(), "report.html", "text/html")
