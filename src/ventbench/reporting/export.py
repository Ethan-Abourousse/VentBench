"""Export simulation data and self-contained HTML reports."""

import csv
import html
from dataclasses import asdict, fields
from pathlib import Path

from ventbench.simulation import Sample, Scenario
from ventbench.verification.analysis import Metrics, Verdict


def write_csv(path: Path, samples: list[Sample]) -> None:
    """Write all samples and explicit-unit column names."""
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=[field.name for field in fields(Sample)])
        writer.writeheader()
        writer.writerows(asdict(sample) for sample in samples)


def write_html(
    path: Path, scenario: Scenario, metrics: Metrics, verdicts: list[Verdict],
    samples: list[Sample], note: str | None = None,
    sample_fields: tuple[str, ...] | None = None,
) -> None:
    """Write a self-contained HTML document with configuration and samples."""
    def table(headers: list[str], rows: list[list[object]]) -> str:
        head = "".join(f"<th>{html.escape(str(item))}</th>" for item in headers)
        body = "".join(
            "<tr>" + "".join(f"<td>{html.escape(str(item))}</td>" for item in row) + "</tr>"
            for row in rows
        )
        return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"

    scenario_rows = [[key, value] for key, value in asdict(scenario).items()]
    metric_rows = [[key, value] for key, value in asdict(metrics).items()]
    verdict_rows = [
        [v.requirement, v.metric, v.value, v.operator, v.threshold, "PASS" if v.passed else "FAIL"]
        for v in verdicts
    ]
    displayed_sample_fields = (
        list(sample_fields) if sample_fields is not None
        else [field.name for field in fields(Sample)]
    )
    sample_rows = [
        [getattr(sample, key) for key in displayed_sample_fields]
        for sample in samples
    ]
    content = (
        "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<title>VentBench simulation report</title>"
        "<style>body{font-family:sans-serif;margin:2rem}table{border-collapse:collapse}"
        "td,th{border:1px solid #aaa;padding:.3rem;text-align:left}</style></head><body>"
        "<h1>VentBench simulation report</h1>"
        "<p>Educational simulation only. Synthetic parameters and thresholds; "
        "not clinically or regulatorily validated.</p>"
        + (f"<p>{html.escape(note)}</p>" if note else "")
        + "<h2>Scenario</h2>" + table(["Parameter", "Value"], scenario_rows)
        + "<h2>Metrics</h2>" + table(["Metric", "Value"], metric_rows)
        + "<h2>Verdicts</h2>"
        + table(["Requirement", "Metric", "Value", "Operator", "Threshold", "Verdict"], verdict_rows)
        + "<h2>Samples</h2>" + table(displayed_sample_fields, sample_rows) + "</body></html>"
    )
    path.write_text(content, encoding="utf-8")
