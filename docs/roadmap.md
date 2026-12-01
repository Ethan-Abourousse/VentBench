# Roadmap and acceptance criteria

Each milestone is complete only when its focused automated checks pass. The
numbers below are synthetic engineering criteria, not clinical requirements.

1. **Foundation:** documented scope, architecture, units, assumptions and
   reproducible setup; Python imports and C++ build succeed.
2. **Lung model:** passive RC response is within 2% of the analytical response
   for a suitable timestep; volume remains nonnegative; seeded runs reproduce.
3. **C++ controller:** Google Test covers saturation, anti-windup and reset;
   Python integration exercises the same compiled library and breathing FSM.
4. **Virtual SNMP (implemented):** GET returns simulation scalars through
   loopback; an unavailable endpoint produces a bounded timeout; MIB and
   adapter mapping are documented. This is a fixed-snapshot, read-only
   demonstrator, not live monitoring or real-device compatibility.
5. **Faults and signals:** timed leak, obstruction, compliance change, actuator
   limitation, seeded sensor faults and SNMP packet loss have focused tests.
   Filtering and flow-sign transitions are checked on known and selected
   simulated signals; tracking statistics and finite-window response metrics
   have known-signal tests.
6. **Verification:** the seven-case suite includes nominal, timestep boundary
   and degraded scenarios. It records individual actual and expected verdicts,
   measurements and configuration, and checks an expected performance failure.
7. **Dashboard and reports:** the dashboard compares nominal and degraded
   signals, measurements, fault intervals and performance. CSV, HTML and suite
   JSON record parameters, measurements and verdicts.
8. **Documentation and CI:** setup, equations, limitations, measured example
   results, dashboard captures, requirements, test plan and simplified FMEA are
   included. CI is configured to build C++, run both test suites and upload
   simulation results; its GitHub execution requires publishing these changes.

Advanced features are deliberately not considered complete merely because a
folder or placeholder exists.
