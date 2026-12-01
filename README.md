# VentBench

An educational virtual ventilator verification demonstrator combining a
single-compartment RC lung, a discrete C++ PID controller, Python orchestration,
synthetic acceptance checks, and a Streamlit dashboard.

> **Educational simulation only.** All parameters, scenarios and thresholds
> are synthetic. This is not a medical device, a clinical simulator, a claim of
> regulatory compliance, or an interface compatible with real ventilators.

## Current status

Working: deterministic RC lung, passive expiration, optional constant leak,
breathing-cycle state machine, native C++ PID with saturation and conditional
integration, YAML scenarios, two configurable demonstration checks, CSV and
self-contained HTML reports, and a dashboard comparing the selected scenario
with a default nominal run. Python and Google Test tests and a GitHub Actions
workflow are included.

Not implemented: SNMP agent/client/MIB and device adapters; stochastic sensor
faults and seed handling; obstruction and time-varying mechanics; communication
loss; signal filtering and automatic phase detection; comprehensive response
time/stability analysis; clinical or regulatory validation. See
[roadmap](docs/roadmap.md) for milestones and acceptance criteria.

## Architecture

```mermaid
flowchart LR
    Y[Scenario YAML] --> S[Python simulation]
    S --> C[C++ PID via ctypes]
    C --> L[RC lung / optional leak]
    L --> S
    S --> V[Metrics and synthetic verdicts]
    V --> R[CSV and HTML]
    V --> D[Streamlit / Plotly]
```

See the [technical specification](docs/technical-specification.md) for equations,
units, interfaces and assumptions, and the [verification plan and FMEA](docs/validation.md)
for requirement traceability and limitations.

## Setup on macOS

Prerequisites: Python 3.11 or later, CMake 3.24 or later, and a C++17 compiler
(for example Apple Command Line Tools). Google Test is downloaded by CMake
when tests are enabled, so the first build needs internet access. Dependencies
are free and no medical equipment is required.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
# If CMake is not already available:
python -m pip install 'cmake>=3.24,<4'
cmake -S cpp -B build/cpp
cmake --build build/cpp
ctest --test-dir build/cpp --output-on-failure
python -m pytest -q
```

The Python binding loads `build/cpp/libventbench_pid.dylib` on macOS or
`build/cpp/libventbench_pid.so` on Linux. Build the native library before
running Python tests or the application. The repository is designed for local
macOS and Linux development; Windows is not currently supported.

## Run

From the project root, after activating the environment and building C++:

```bash
export PYTHONPATH=src
python -m ventbench scenarios/nominal.yaml --output results/nominal
python -m ventbench scenarios/leak.yaml --output results/leak
streamlit run dashboard/app.py
```

The command writes `samples.csv` and `report.html` under the selected output
directory. It exits with status 1 if any criterion fails; invalid configuration
or unavailable native libraries are reported as errors. Thresholds can be
changed in `config/thresholds.yaml` or selected using `--thresholds PATH`.
Results and build directories are excluded from Git. The dashboard can adjust
resistance, compliance and inspiratory target; it compares against the
unchanged default nominal scenario and offers both downloads.

## Reproducible example

With the included scenarios, a 0.01 s step and a 20 s simulation produce five
complete inspirations:

| Metric | Nominal | Leak |
|---|---:|---:|
| Mean absolute end-inspiration pressure error (cmH2O) | 0.883 | 1.825 |
| Mean end-inspiration volume above rest (L) | 0.456 | 0.409 |
| Maximum inspiratory overshoot (cmH2O) | 0.000 | 0.000 |
| Demonstration checks | PASS | PASS |

These are results of this simplified closed-loop model, not performance of a
real ventilator. Both scenarios pass the deliberately permissive default
thresholds, so this example does **not** claim leak detection. Refer to the
report for actual thresholds and data. A dashboard screenshot is not yet
included; run the application locally to inspect it.
