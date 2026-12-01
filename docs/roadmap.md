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
5. **Faults and signals (in progress):** leak and static resistance-increase
   obstruction are modeled; causal filtering and flow-sign transitions are
   tested on known signals and the included degraded scenarios. Remaining:
   reproducible noise and sensor faults, broader degraded-scenario phase
   evaluation, and additional tracking/statistical analysis.
6. **Verification:** nominal, boundary and degraded scenarios are run through
   configurable thresholds; intentional failures return FAIL; requirements,
   tests and results are traceable.
7. **Dashboard and reports:** one scenario can be run and plotted locally;
   CSV and self-contained HTML include samples, parameters and verdicts;
   nominal/degraded comparison uses the same runner.
8. **Documentation and CI:** setup, equations, limitations, measured example
   results, dashboard imagery, requirements, test plan and simplified FMEA are
   available; CI builds C++ and runs Python and C++ tests.

Advanced features are deliberately not considered complete merely because a
folder or placeholder exists.
