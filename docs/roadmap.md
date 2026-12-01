# Roadmap and acceptance criteria

Each milestone is complete only when its focused automated checks pass. The
numbers below are synthetic engineering criteria, not clinical requirements.

1. **Foundation:** documented scope, architecture, units, assumptions and
   reproducible setup; Python imports and C++ build succeed.
2. **Lung model:** passive RC response is within 2% of the analytical response
   for a suitable timestep; volume remains nonnegative; seeded runs reproduce.
3. **C++ controller:** Google Test covers saturation, anti-windup and reset;
   Python integration exercises the same compiled library and breathing FSM.
4. **Virtual SNMP (implemented):** fixed-snapshot mode remains available, and
   live mode publishes advancing simulation measurements over loopback. Two
   adapters provide different experimental OIDs and scaling behind a common
   interface. Tests cover live updates, model switching, packet loss and
   recovery. These are read-only educational mappings, not real-device
   compatibility.
5. **Faults and signals:** timed leak, obstruction, compliance change, actuator
   limitation, seeded sensor faults and SNMP packet loss have focused tests.
   Filtering and flow-sign transitions are checked on known and selected
   simulated signals; tracking statistics and finite-window response metrics
   have known-signal tests.
6. **Verification:** the seven-case offline suite includes nominal, timestep boundary
   and degraded scenarios. It records individual actual and expected verdicts,
   measurements and configuration, and checks an expected performance failure.
   The separate live pipeline acquires through SNMP during active playback,
   detects measured-flow transitions, applies the synthetic criteria, and
   reports acquisition timing, failures and recovery.
7. **Dashboard and reports:** the dashboard compares nominal and degraded
   signals, measurements, fault intervals and performance. Users can select
   synthetic profiles and adapters, run live SNMP verification, and download
   acquired CSV, timing, JSON and HTML evidence.
8. **Documentation and CI:** setup, equations, limitations, measured example
   results, dashboard captures, requirements traceability, test plan and
   simplified FMEA are included. CI is configured to build C++, run both test
   suites, execute the live SNMP smoke pipeline and upload verification
   artifacts. Remote workflow success requires publishing the changes.

The respiratory profiles in `config/respiratory-profiles.yaml` are fully
configurable synthetic examples only. Neither those settings nor any pipeline
PASS result implies clinical validation, regulatory compliance, or compatibility
with real medical devices.

Advanced features are deliberately not considered complete merely because a
folder or placeholder exists.
