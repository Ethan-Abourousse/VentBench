# VentBench

An educational virtual ventilator verification demonstrator combining a
single-compartment RC lung, a discrete C++ PID controller, Python orchestration,
synthetic acceptance checks, and a Streamlit dashboard.

> **Educational simulation only.** All parameters, scenarios and thresholds
> are synthetic. This is not a medical device, a clinical simulator, a claim of
> regulatory compliance, or an interface compatible with real ventilators.

## Current status

Working: RC lung, breathing-cycle state machine, native C++ PID, seeded sensor
noise/drift/freeze, timed leak, obstruction, compliance and actuator faults,
local SNMP packet-loss injection, filtering, flow-sign detection, and tracking
and finite-window response analysis. YAML scenarios, configurable synthetic
verdicts, a seven-case verification suite, CSV/HTML/JSON reports, and a
Streamlit dashboard are included.

Limitations: the SNMP agent serves fixed snapshots, not live streaming; no
other device adapters are implemented. Phase inference has not been validated
for arbitrary faults. Finite-window response metrics do not prove stability.
The project is not clinically or regulatorily validated. The GitHub Actions
workflow is configured, but its execution on GitHub requires publishing the
current changes. See [roadmap](docs/roadmap.md) for milestone evidence.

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
    S -. Fixed snapshot .-> A[Loopback SNMP agent]
    A -. SNMPv2c GET .-> N[SNMP client / model adapter]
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
available port and prints it. The agent publishes a **fixed** simulation sample:
it does not advance over time. Python integrations can explicitly call
`VirtualAgent.update()` on the agent's event loop. A single multi-OID GET
returns a coherent snapshot; failures, unknown objects and timeouts are errors.
SNMP pressure, flow and volume are sensor measurements, including injected
sensor faults, not the physical ground truth. To simulate total communication
loss, add `--drop-requests` to `serve`; the client times out. In Python,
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
