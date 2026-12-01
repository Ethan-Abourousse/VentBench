# Verification plan and simplified FMEA

| Requirement | Verification evidence |
|---|---|
| VB-001 | `tests/test_simulation.py`: unknown keys; `tests/test_lung.py`: invalid mechanics |
| VB-002 | `tests/test_faults.py`: repeated seeded noisy runs and changed-seed differences |
| VB-003 | `tests/test_lung.py`: analytical RC response; `tests/test_simulation.py`: phase cycle |
| VB-004 | `cpp/tests/test_pid.cpp`: saturation, anti-windup, reset; `tests/test_faults.py`: downstream actuator fault |
| VB-005 | `tests/test_faults.py`: timed leak, mechanics, actuator and seeded sensors; `tests/test_snmp.py`: loss and recovery |
| VB-006 | `tests/test_reporting.py` and `tests/test_verification_suite.py`: `DEMO-001` and `DEMO-002`, including an expected FAIL and a regression FAIL |
| VB-007 | `tests/test_reporting.py`: data exports; `tests/test_dashboard.py`: scenario switching |
| VB-008 | `tests/test_snmp.py`: loopback GET, updates, unknown OID, timeout, invalid data, port collision and separate-process client/agent; `docs/mibs/VENTBENCH-MIB.txt`: both experimental adapter mappings |
| VB-009 | `.github/workflows/ci.yml`: CMake, CTest, Pytest, offline suite and artifact upload; GitHub execution requires publishing these changes |
| VB-010 | `tests/test_live_stream.py`: sample counts, final publication and loss interval restoration; `tests/test_snmp_pipeline.py`: active stream acquisition |
| VB-011 | `tests/test_snmp.py`: both adapter round trips, distinct OIDs/scaling and switching |
| VB-012 | `tests/test_snmp_pipeline.py`: live acquisition, transition analysis, report output and recoverable packet loss; `scenarios/live-smoke.yaml`: CI smoke input |
| VB-013 | `tests/test_profiles.py` and `tests/test_snmp_pipeline.py`: distinct synthetic mechanics/timing and profile selection |
| VB-014 | `tests/test_snmp.py`, `tests/test_live_stream.py`, and `tests/test_snmp_pipeline.py`: timeout, stale reads, recovery, switching, timing and live interruption |

Flow processing is checked against known sequences and transitions in the
included nominal, static leak, static obstruction and seeded sensor scenarios in
`tests/test_signal_processing.py`. These tests do not establish reliability
under untested faults or clinical conditions.

Run `python -m ventbench.verification --output results/suite` after setup.
The [suite manifest](../config/verification-suite.yaml) maps each test case to
its expected `DEMO-001` and `DEMO-002` verdicts. The generated `suite.json`
contains the actual value, threshold, requirement, case, configuration, expected
result and regression result; each case also has a CSV and HTML report.
A performance FAIL can be an expected regression PASS: these are distinct.
The synthetic default limits do not imply leak detection, device safety or
clinical acceptance.

Run the end-to-end loopback acquisition pipeline using
`python -m ventbench.verification.snmp_pipeline scenarios/live-smoke.yaml
--output results/snmp-verification --step-period 0.05 --acquisition-period
0.05`. It writes acquired signal and timing CSV files, JSON quality/verdict
data, and an HTML report when a full breath is captured. Live performance
verdicts use device measurements; the pipeline cannot infer sensor accuracy
without exposing simulator ground truth. The local SNMP agent binds only to
127.0.0.1. The updated GitHub workflow publishes these artifacts when it runs;
remote success for this worktree remains unverified until changes are pushed.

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
