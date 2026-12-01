# Verification plan and simplified FMEA

| Requirement | Verification evidence |
|---|---|
| VB-001 | `tests/test_simulation.py`: unknown keys; `tests/test_lung.py`: invalid mechanics |
| VB-002 | `tests/test_simulation.py`: repeated deterministic run; random faults not yet implemented |
| VB-003 | `tests/test_lung.py`: analytical RC response; `tests/test_simulation.py`: phase cycle |
| VB-004 | `cpp/tests/test_pid.cpp`: saturation, anti-windup, reset |
| VB-005 | `tests/test_lung.py` and `tests/test_simulation.py`: leak and static obstruction; other faults pending |
| VB-006 | `tests/test_reporting.py`: `DEMO-001` and `DEMO-002`, including a deliberate FAIL |
| VB-007 | `tests/test_reporting.py`: data exports; `tests/test_dashboard.py`: scenario switching |
| VB-008 | `tests/test_snmp.py`: loopback GET, updates, unknown OID, timeout, invalid data, port collision and separate-process client/agent; `docs/mibs/VENTBENCH-MIB.txt`: MIB |
| VB-009 | `.github/workflows/ci.yml`: configured; GitHub execution requires publishing the repository |

Flow processing is checked against known sequences and transitions in the
included nominal, static leak and static obstruction scenarios in
`tests/test_signal_processing.py`. These tests do not establish reliability
under untested faults or clinical conditions.

These are engineering checks for a teaching model, not clinical validation.
Consult local test output and CI for actual execution status.

| Failure mode | Potential effect in simulation | Mitigation / verification |
|---|---|---|
| Explicit Euler timestep too large | Numerical instability or inaccurate curves | Validate timestep and compare to analytical solution |
| Actuator saturation | Setpoint not attained, integrator windup | Clamp output and test conditional integration |
| Sensor drift or freeze | Incorrect control and analysis | Inject faults and expose true and measured values |
| Communication loss | Missing or stale measurements | Bounded timeout and explicit error reporting |
| Invalid scenario | Misleading output or crash | Validate types, units and ranges before running |
| Misinterpreted synthetic threshold | False clinical or regulatory inference | Explicit educational warning in documentation and reports |
