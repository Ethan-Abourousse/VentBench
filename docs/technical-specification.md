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
    Runner -. fixed snapshot .-> SNMP[Virtual SNMP agent]
    SNMP -. UDP .-> Client[Python SNMP client]
```

The simulation owns virtual time: no wall-clock timing is required for numerical
results. The controller does not depend on Python or the lung model. A narrow
C ABI allows Python to invoke a compiled C++ library with `ctypes`. SNMP is
an optional read-only observation boundary, not a control loop or a real-device
integration. Scenarios define the step size, duration, lung, controller and
breathing profile. Stochastic faults and seed configuration are planned.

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
airway resistance and does not model a time-varying or nonlinear blockage.
Closed-loop compensation can reverse the ordering of nominal and obstructed
volumes later in inspiration, so the first-inspiration transient and slower
passive expiration, rather than a universal volume decrease, are checked.

The discrete PID uses measured elapsed simulation time, output saturation and
conditional integration to avoid integrating further into saturation. PID
parameters are demonstrator parameters, not clinical tuning.

Samples are stamped at the end of each timestep; flow values are evaluated at
the start of that timestep. The simulation requires a timestep no greater than
one tenth of the effective RC time constant, including the leak conductance.
Phase lengths and total duration must be whole numbers of timesteps.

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

## Interfaces and quality requirements

* `VB-001`: scenario parameters and thresholds shall be explicit and validated;
  units and defaults shall be documented.
* `VB-002`: identical scenario and seed shall produce identical samples.
* `VB-003`: simulations shall produce timestamp, phase, pressure, flow, volume,
  setpoint and actuator command with explicit units.
* `VB-004`: controller output shall respect actuator limits; integrator shall
  not wind up further when saturated.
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
