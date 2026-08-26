# RTL Verification Checklist — Timestamp/Stream-Health Monitor

Required cases for `rtl/timestamp_health_monitor.sv`:

1. First sample initializes stream state.
2. Nominal IMU interval remains healthy.
3. IMU interval > 8 ms raises `imu_gap`.
4. Nominal GNSS interval remains healthy.
5. GNSS interval > 64 ms raises `gnss_gap`.
6. GNSS elapsed time > 96 ms raises `gnss_stale`.
7. Duplicate timestamp raises `duplicate`.
8. Out-of-order timestamp raises `out_of_order`.
9. Reset clears flags/state.
10. Counters/state integration is handled by the surrounding design.

This is a verification checklist, not a testbench. No simulator run, no
waveform, and no pass/fail evidence exist for it or for
`timestamp_health_monitor.sv` in this repository.

---

**Integration note (Person D, 2026-08-26):** received from Person H as
`sim/test_timestamp_health_monitor.py` — a `.py` file containing only
comments (no test code, no assertions, no imports). Renamed to `.md`
and moved here rather than placed in `tests/`, since a file named like
a pytest module but containing zero executable tests would be
misleading there (pytest would silently collect 0 tests from it, which
could read as "0 failures" rather than "no tests exist"). This does
**not** close the long-standing gap that H's actual golden-model
implementation (`src/integrity_observer/timestamp_health_monitor.py`)
and a real, runnable test suite (`tests/test_timestamp_health_monitor.py`)
have never been pushed to this repository — see
`docs/hardware_decisions_h_week4.md` item 9.

**Scope call (2026-08-26):** that code/test gap, and a real testbench
for `timestamp_health_monitor.sv`, are explicitly **not required for
v0** — deferred as future scope, not chased further this sprint.
