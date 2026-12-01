# VentBench

An educational virtual ventilator verification demonstrator combining a
single-compartment RC lung, a discrete C++ PID controller, Python orchestration,
synthetic acceptance checks, and a Streamlit dashboard.

> **Educational simulation only.** All parameters, scenarios and thresholds
> are synthetic. This is not a medical device, a clinical simulator, a claim of
> regulatory compliance, or an interface compatible with real ventilators.

## Current status

Working: RC lung, breathing-cycle state machine, native C++ PID, seeded sensor
noise/drift/freeze, timed leak, obstruction, compliance, actuator and
communication faults, fixed and live loopback SNMP, two interchangeable
synthetic device adapters, signal filtering and flow-sign detection. Configurable
respiratory profiles, an SNMP-acquired end-to-end verification pipeline, a
seven-case offline suite, CSV/HTML/JSON artifacts, and an interactive dashboard
are included.

Limitations: phase inference has not been validated for arbitrary faults.
Finite-window response metrics do not prove stability, and the live SNMP
pipeline evaluates only measurements that it successfully acquires. The project
is not clinically or regulatorily validated and cannot connect to real devices.
The updated CI workflow includes a live local SNMP smoke run; its execution on
GitHub requires publishing these changes. See the [roadmap](docs/roadmap.md)
and [traceability matrix](docs/requirements-traceability.csv) for evidence.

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
    S --> L[Live sample publisher]
    L --> A[Loopback SNMP agent]
    A --> N[SNMP client / device adapter]
    N --> V[Acquisition, flow transitions and acceptance checks]
    V --> R[Timed acquisition CSV / JSON / HTML]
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
python -m ventbench scenarios/obstruction.yaml --output results/obstruction
python -m ventbench.verification --output results/suite
streamlit run dashboard/app.py
```

The command writes `samples.csv` and `report.html` under the selected output
directory. It exits with status 1 if any criterion fails; invalid configuration
or unavailable native libraries are reported as errors. Thresholds can be
changed in `config/thresholds.yaml` or selected using `--thresholds PATH`.
Results and build directories are excluded from Git. The dashboard can adjust
resistance, compliance, inspiratory target and seed; it compares against the
unchanged default nominal scenario and offers both downloads. Timed fault
settings are specified in scenario YAML. The dashboard shades configured
fault intervals and overlays physical truth and measurements; shading is not
an automatically detected anomaly.

The dashboard also lets you select a synthetic respiratory profile and one of
the two simulated SNMP mappings. **Run live SNMP verification** streams the
active scenario to the loopback agent, acquires measurements, reports
communication gaps and recovery, checks measured-flow transitions, and offers
CSV/JSON/HTML output. Acquired SNMP measurements do not contain physical
ground truth; the pipeline explicitly does not infer sensor accuracy.

Synthetic profiles are defined in
[`config/respiratory-profiles.yaml`](config/respiratory-profiles.yaml). They
change resistance, compliance, cycle duration and inspiratory duration, but
they are not patient categories, clinical settings or validated breathing
patterns. `docs/requirements-traceability.csv` maps requirements to code and
tests.

The suite manifest defines expected individual performance verdicts. The
included actuator fault intentionally fails `DEMO-001`; the suite reports a
regression PASS when this expected failure is observed. `results/suite/suite.json`
records each configuration, measurement, threshold and actual/expected
verdict, alongside per-case CSV and HTML reports.

Example additions to a scenario:

```yaml
seed: 42
faults:
  start_s: 4.0
  end_s: 12.0
  leak_resistance: 15.0
  resistance_multiplier: 2.0
  compliance_multiplier: 0.6
  actuator_max: 9.0
  pressure_sensor: {noise_std: 0.2, drift_per_s: 0.3}
  flow_sensor: {noise_std: 0.03}
  volume_sensor: {freeze: true}
```

Faults are active on `[start_s, end_s)`; endpoints must align with the timestep.
The sensor values and downstream actuator limit are synthetic. See the
[technical specification](docs/technical-specification.md) for units, sampling
timing, controller feedback and limitations.

![Nominal dashboard overview](docs/dashboard.png)

![Pressure measurements during a synthetic sensor fault](docs/dashboard-sensor.png)

The flow chart overlays a five-sample causal moving average and sign
transitions inferred using a 0.02 L/s hysteresis threshold. The filter starts
with a shorter window and introduces delay; the detector retains its last phase
within the deadband. Detected flow direction is not necessarily the commanded
phase or a clinical respiratory phase, especially during faults. Acceptance
verdicts continue to use simulated phases, not inferred phases.

## Local SNMP demonstration

In one terminal, after setup:

```bash
export PYTHONPATH=src
python -m ventbench.communication serve scenarios/nominal.yaml --sample-index 149
```

In a second terminal:

```bash
export PYTHONPATH=src
python -m ventbench.communication read
```

Stop the agent with Ctrl+C. Both commands use IPv4 loopback (`127.0.0.1`) and
UDP port 1161; `--port` changes the port, and `serve --port 0` selects an
available port and prints it. The `serve` command retains its **fixed-snapshot**
behavior. To publish advancing samples, use:

```bash
python -m ventbench.communication live scenarios/nominal.yaml \
  --adapter ventbench-compact --profile stiff_slow --port 1161
```

The `live` command updates a complete snapshot at every virtual timestep;
`--step-period` controls wall-clock pacing without changing numerical
simulation time. Communication-loss intervals are injected by scenario faults
and restored when the stream ends or is cancelled. The common device client
can select `ventbench-standard` or `ventbench-compact`; each has distinct OIDs
and integer scales. A single multi-OID GET returns a coherent snapshot;
failures, unknown objects and timeouts are errors. Fixed mode also accepts
`--adapter` on both `serve` and `read` so the same selected mapping is used at
each end.
SNMP pressure, flow and volume are sensor measurements, including injected
sensor faults, not the physical ground truth. Run the automated live
acquisition and verification pipeline (also used by CI) with:

```bash
python -m ventbench.verification.snmp_pipeline scenarios/live-smoke.yaml \
  --output results/snmp-verification --adapter ventbench-standard \
  --step-period 0.05 --acquisition-period 0.05
```

Artifacts include acquired sample and timing CSV files, verification JSON,
and an HTML report when a complete inspiration/expiration was acquired.
Communication errors, stale measurements, recoveries, acquisition cadence and
flow-transition coverage are recorded. Acceptance metrics use acquired
measurements, not inaccessible physical ground truth; sensor-error accuracy is
explicitly marked unavailable. To simulate total communication loss, add
`--drop-requests` to `serve`; the client times out. In Python,
`VirtualAgent.set_communication_loss(True/False)` toggles and recovers loss.

The protocol is SNMPv2c with the public community and no encryption or
authentication. It is intentionally loopback-only, read-only, and unsuitable
for production or real devices. No SET interface is exposed. The
[MIB](docs/mibs/VENTBENCH-MIB.txt) defines signed Integer32 scalars under the
**unregistered experimental** OID `1.3.6.1.3.9999.1`: this is not an assigned
enterprise number and can collide with other experiments. Every scalar has
instance suffix `.0`. Pressure, flow, volume, target, resistance and PEEP use a
factor of 1,000; compliance uses 1,000,000; time uses milliseconds. Phase is
1 for inspiration and 2 for expiration. Quantization rounds to the nearest
integer and out-of-range values are rejected. The adapter in
`src/ventbench/communication/schema.py` isolates these identifiers and units.
The compact adapter uses its own `.2.1.0`–`.2.9.0` mapping and signal-specific
scales (pressure, target, PEEP and resistance ×100; flow, volume and compliance
×10,000; time ×100); phase remains integer-coded. These identifiers are equally
experimental and do not imply compatibility with another system.
The client uses a timeout of one second and zero retries by default; adjust
with `read --timeout` and `--retries`. The timeout is per attempt, and scheduler
and PySNMP timer resolution add overhead.

## Reproducible example

With the included scenarios, a 0.01 s step and a 20 s simulation produce five
complete inspirations:

| Metric | Nominal | Leak | Actuator fault |
|---|---:|---:|---:|
| Mean absolute end-inspiration pressure error (cmH2O) | 0.883 | 1.825 | 4.067 |
| `DEMO-001` (limit 2.0 cmH2O) | PASS | PASS | FAIL |
| `DEMO-002` overshoot (limit 1.0 cmH2O) | PASS | PASS | PASS |

These are results of this simplified closed-loop model, not performance of a
real ventilator. Nominal and leak scenarios both pass the deliberately
permissive default thresholds, so this example does **not** claim leak
detection. Refer to the report for actual thresholds and data.
