# VentBench technical specification

## Intended use and boundaries

VentBench is an educational, entirely virtual engineering demonstrator. All
values, faults and acceptance thresholds are synthetic. It is not a medical
device, a clinical simulator, a regulatory compliance claim, or an interface
to real ventilators. The model omits gas exchange, patient effort, circuit
inertance, nonlinear mechanics, and many safety functions.

## Architecture

```mermaid
flowchart LR
    YAML[Scenario YAML] --> Runner[Simulation runner]
    Runner --> FSM[Breathing state machine]
    Runner --> PID[C++ discrete PID]
    PID --> Lung[RC lung and faults]
    Lung --> Sensors[Sensor faults]
    Sensors --> Runner
    Runner --> Analysis[Signal analysis and verdicts]
    Analysis --> CSV[CSV and HTML reports]
    Analysis --> UI[Streamlit / Plotly dashboard]
    Runner --> Stream[Time-paced sample publisher]
    Stream --> SNMP[Loopback virtual SNMP agent]
    SNMP --> Client[SNMP client and device adapter]
    Client --> Pipeline[Live acquisition and verification]
    Pipeline --> CSV[Acquisition timing, CSV, JSON and HTML]
```

The simulation owns virtual time: no wall-clock timing is required for numerical
results. The controller does not depend on Python or the lung model. A narrow
C ABI allows Python to invoke a compiled C++ library with `ctypes`. SNMP is
an optional read-only observation boundary, not a control loop or a real-device
integration. Scenarios define the step size, duration, lung, controller,
breathing profile, random seed and optional time-bounded faults.

## Physics and numerical assumptions

Pressure is in cmH2O, volume in litres, time in seconds, flow in L/s, resistance
in cmH2O s/L and compliance in L/cmH2O. The single-compartment model is

```
P_alv = PEEP + V / C
Q_in = (P_source - P_alv) / R
Q_leak = max(P_alv - PEEP, 0) / R_leak  (zero when no leak)
dV/dt = Q_in - Q_leak
```

`V` is volume above the resting volume. The explicit Euler update clamps `V`
to zero, representing the limited validity of this simplified model below
resting volume. Source pressure is a synthetic actuator command, not a
representation of a real valve or pump. A timestep must be small relative to
the RC time constant; numerical convergence must be tested. Inspiration
tracks an alveolar-pressure target and expiration sets source pressure to
PEEP, allowing passive exhalation. Pressure is alveolar model pressure;
flow is circuit flow entering the lung, before the leak.
The obstruction scenario represents a static increase in total series
resistance. The model does not distinguish an obstructed circuit from increased
airway resistance and does not model nonlinear blockage. Timed resistance and
compliance changes are instantaneous piecewise-constant steps.
Closed-loop compensation can reverse the ordering of nominal and obstructed
volumes later in inspiration, so the first-inspiration transient and slower
passive expiration, rather than a universal volume decrease, are checked.

The discrete PID uses measured elapsed simulation time, output saturation and
conditional integration to avoid integrating further into saturation. PID
parameters are demonstrator parameters, not clinical tuning.

Samples are stamped at the end of each timestep; flow values are evaluated at
the start of that timestep. The simulation requires a timestep no greater than
one tenth of the effective RC time constant, including the leak conductance
(a relative tolerance of 1e-12 handles floating-point boundary rounding).
Phase lengths and total duration must be whole numbers of timesteps.

## Fault injection and measurement timing

The optional `faults` mapping is active on the half-open interval `[start_s,
end_s)` as evaluated at the beginning of each step; endpoints must align with
the timestep and a missing `end_s` means the end of the simulation. The integer
`seed` defaults to zero. Resistance and compliance multipliers, a parallel
leak resistance and a downstream actuator pressure limit can be combined.
Baseline and injected leaks are parallel conductances. The model retains
volume when compliance changes, so alveolar pressure can jump instantaneously.

Each pressure, flow or volume sensor can have Gaussian `noise_std`, linear
`drift_per_s`, and `freeze`. Drift starts at zero at fault entry; freezing latches
the first affected reading including any noise and drift, until fault exit.
Sensor random generators are independent and deterministically seeded from
the scenario seed. The three measured values are stored separately from
physical values. A measurement is generated after the model step, using the
fault state and elapsed drift time at that step's start. Pressure feedback uses
the preceding measurement; the initial feedback is the undistorted resting
pressure. Flow represents the beginning of the step even though its sample is
stamped at the end.

`controller_command_cm_h2o` is the PID output before the optional downstream
actuator fault; `source_pressure_cm_h2o` is the applied value.
`actuator_limited` records when the fault reduces the command. The PID's own
anti-windup is aware of its configured output limits but **not** of an
unexpected downstream fault limit; integrator windup during that fault is
therefore possible and is part of this simplified fault simulation.

The SNMP snapshot exposes sensor measurements rather than physical ground
truth, and the sample's actual resistance and compliance. The original `serve`
command remains fixed-snapshot. The `live` command calls `VirtualAgent.update`
as virtual samples are generated, pacing wall time independently from the
physical `dt`. A scenario's communication-loss interval makes the local agent
drop packets; the live publisher restores communication on completion or
cancellation.

`ventbench-standard` retains the documented experimental root OIDs and original
scaling. `ventbench-compact` maps the same common snapshot through alternate
sub-identifiers and scales (pressure, target, PEEP and resistance ×100; flow,
volume and compliance ×10,000; time ×100). Both adapters implement one common
snapshot interface. Selecting an adapter is a software-side mapping choice;
neither represents compatibility with a commercial or physical ventilator.

The SNMP verification pipeline acquires during active streaming, tracks
monotonic acquisition timing and communication gaps, detects phases from
measured flow, matches transitions to acquired device phase, and evaluates the
existing synthetic pressure acceptance criteria. Reports distinguish
performance verdicts from acquisition errors/recoveries. Only received
measurements are available at this boundary, so physical sensor error cannot
be calculated; its legacy field is explicitly identified as unavailable rather
than treated as evidence of sensor accuracy.

`config/respiratory-profiles.yaml` defines synthetic combinations of resistance,
compliance, cycle duration and inspiratory duration. These profiles are
parameterized software examples, not patient categories, prescriptions, or
clinical breathing patterns.

## Performance metrics

Tracking error uses true alveolar pressure minus target during complete
inspirations. The analysis reports RMSE, mean signed bias, population standard
deviation, mean sensor error and maximum positive overshoot. For each complete
inspiration, the first observed pressure is the baseline; rise time is the
first time it reaches 90% of the baseline-to-target span. Settling time is the
first sample after which pressure stays within 5% of that span until the
observed end of inspiration. If the span is nonpositive, or the condition is
not reached, that breath is excluded from that mean and its count is reported;
if no breath qualifies the mean is `null`. These finite-window indicators do
not establish asymptotic stability, guarantee future behavior, or constitute
clinical assessments.

## Flow processing

The dashboard applies a causal moving mean to the circuit-flow samples. At
startup it averages the available samples rather than padding with zeros. A
two-sided hysteresis threshold assigns positive flow to inspiration and
negative flow to expiration; inside the deadband the previous state is retained.
Before the first threshold crossing the phase is unknown. A transition is
reported only after an established state switches. Filtering and threshold
crossings introduce latency and may misclassify flow during leaks, near-zero
flow or other faults. The detector is a signal-processing demonstration, not
a clinical phase detector; verification verdicts use simulated phases.
The dashboard compares detected flips with commanded simulation phase
transitions, matching each within ten samples after the expected transition.
Unmatched expected transitions are missed; unmatched detections are extra.
This comparison relies on simulation ground truth and is not an alarm.

## Interfaces and quality requirements

* `VB-001`: scenario parameters and thresholds shall be explicit and validated;
  units and defaults shall be documented.
* `VB-002`: identical scenario and seed shall produce identical samples.
* `VB-003`: simulations shall produce timestamp, phase, pressure, flow, volume,
  setpoint and actuator command with explicit units.
* `VB-004`: controller output shall respect configured controller limits; its
  integrator shall not wind up further into those limits. A downstream actuator
  fault is separately observable and is not fed back to anti-windup.
* `VB-005`: faults shall be independently selectable and their effects
  observable, without silently replacing invalid inputs.
* `VB-006`: acceptance results shall identify requirement, measurement,
  threshold and PASS/FAIL; thresholds are not medical limits.
* `VB-007`: CSV and HTML reports shall contain actual simulation data and
  verdicts. Dashboard results shall use the same simulation path as tests.
* `VB-008`: SNMP measurements shall be exposed by a local virtual agent using
  project OIDs and a documented MIB. Timeouts and protocol errors shall be
  surfaced; adapters shall isolate device-specific identifiers.
* `VB-009`: Python and C++ tests shall run unattended in CI, with deterministic
  numerical tests and negative cases.
* `VB-010`: the live publisher shall update complete snapshots during a running
  simulation while the fixed-snapshot command remains available.
* `VB-011`: at least two simulated adapters shall expose a common snapshot
  interface with distinct documented OIDs and signal scaling.
* `VB-012`: live verification shall acquire data over local SNMP, detect flow
  transitions, evaluate acceptance criteria, and preserve acquisition quality
  evidence in reports.
* `VB-013`: YAML respiratory profiles shall configure distinct synthetic lung
  mechanics and cycle timing without implying clinical meaning.
* `VB-014`: tests shall cover communication loss, stale data, recovery, adapter
  switching and observed acquisition timing.

The requirement-to-code-to-test mapping is maintained in
[`requirements-traceability.csv`](requirements-traceability.csv). The live
pipeline is also invoked by CI on a short synthetic smoke scenario; a successful
local run is not evidence that the remote GitHub Actions job has run for an
unpublished revision.

## Current demonstration acceptance checks

`DEMO-001` limits the mean absolute alveolar-pressure error at the end of
complete inspirations. `DEMO-002` limits the maximum positive pressure
overshoot during complete inspirations. A complete inspiration must be
followed by expiration within the simulation; a truncated final inspiration
is excluded. Both limits are read from `config/thresholds.yaml`. These checks
demonstrate the mechanism only; a PASS does not establish safety or efficacy.

## Safety and verification constraints

No automatic connection to physical devices is provided. Network access, when
implemented, must be opt-in and default to loopback. Simulated alarms and
fault detection are engineering demonstrations only. No regulatory standards
or clinical performance are claimed. Validation reports must record scenario
configuration and thresholds.
