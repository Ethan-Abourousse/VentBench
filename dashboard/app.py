"""Local educational dashboard for VentBench."""

import tempfile
from dataclasses import replace
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

from ventbench.reporting.export import write_csv, write_html
from ventbench.signal_processing.flow import detect_phases, moving_average
from ventbench.simulation import Sample, load_scenario, run
from ventbench.verification.analysis import analyze, evaluate, load_thresholds

ROOT = Path(__file__).resolve().parents[1]
st.set_page_config(page_title="VentBench", layout="wide")
st.title("VentBench")
st.warning(
    "Educational simulation only. Parameters and thresholds are synthetic; "
    "not for clinical use or real medical devices."
)
profile = st.sidebar.selectbox("Scenario", ["nominal", "leak", "obstruction"])
base = load_scenario(ROOT / "scenarios" / f"{profile}.yaml")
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

try:
    scenario = replace(
        base, lung=replace(base.lung, resistance=resistance, compliance=compliance),
        target=target,
    )
    samples = run(scenario)
    baseline = run(load_scenario(ROOT / "scenarios" / "nominal.yaml"))
    metrics = analyze(samples)
    verdicts = evaluate(metrics, load_thresholds(ROOT / "config" / "thresholds.yaml"))
except (ValueError, RuntimeError, OSError) as exc:
    st.error(f"Cannot run simulation: {exc}")
    st.stop()

cols = st.columns(3)
cols[0].metric("Complete inspirations", metrics.completed_breaths)
cols[1].metric("Mean end-inspiration error", f"{metrics.mean_end_inspiration_error_cm_h2o:.2f} cmH2O")
cols[2].metric("Mean end-inspiration volume", f"{metrics.mean_end_inspiration_volume_l:.3f} L")
st.subheader("Comparison with default nominal scenario")


def chart(label: str, field: str, selected: list[Sample], reference: list[Sample]) -> None:
    """Plot selected and reference signals on the same virtual clock."""
    figure = go.Figure()
    for name, data in [("Selected", selected), ("Default nominal", reference)]:
        figure.add_scatter(
            x=[sample.time_s for sample in data],
            y=[getattr(sample, field) for sample in data],
            name=name,
            mode="lines",
        )
    figure.update_layout(title=label, xaxis_title="Time (s)", yaxis_title=label)
    st.plotly_chart(figure, width="stretch")


chart("Alveolar pressure (cmH2O)", "pressure_cm_h2o", samples, baseline)
filtered_flow = moving_average((sample.flow_l_s for sample in samples), window=5)
_, transitions = detect_phases(filtered_flow, threshold=0.02)
flow_figure = go.Figure()
for label, data in [("Selected", samples), ("Default nominal", baseline)]:
    flow_figure.add_scatter(
        x=[sample.time_s for sample in data],
        y=[sample.flow_l_s for sample in data],
        name=label, mode="lines",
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
st.plotly_chart(flow_figure, width="stretch")
st.caption(
    "Flow sign inferred with a five-sample causal mean and ±0.02 L/s hysteresis; "
    "markers indicate sign changes, not clinically validated phase detection."
)
chart("Volume above rest (L)", "volume_l", samples, baseline)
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
