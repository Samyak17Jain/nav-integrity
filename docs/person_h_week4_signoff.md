# Person H — Week 4 Sign-off

**Owner:** Person H  
**Date:** 2026-08-26  
**Status:** APPROVED / SIGNED OFF FOR WEEK 4 DELIVERABLES

## Scope signed off

I confirm that the Week 4 hardware work is defined as a **Timestamp + Stream-Health Monitor** only.

The v0 boundary is:

```text
PX4 uORB
    ↓
Timestamp + Stream-Health Monitor
    ↓
flags + aggregate state + counters
    ↓
PX4 software response logic
```

The hardware monitor does not implement the EKF, NIS/CUSUM integrity detector, sensor-data modification, actuator control, or mission-level failsafe.

## Decisions recorded

- Logical input boundary: PX4 uORB.
- Primary timestamp: `timestamp`, in microseconds.
- Secondary timestamp: `timestamp_sample`, retained as a future latency signal.
- Verified v0 streams: `sensor_combined` / IMU and `vehicle_gps_position` / GNSS.
- `vehicle_attitude.timestamp`: future extension, not part of the verified v0 replay.
- v0 thresholds: 8 ms IMU gap, 64 ms GNSS gap, 96 ms GNSS stale.
- Outputs: event flags + aggregate health state + historical counters.
- Counter width: 32-bit unsigned, saturating.
- Core algorithm: O(1) state; no FIFO required.
- Physical bus/protocol, MCU vs FPGA, physical uORB bridge, clock target and final register packing remain deployment-stage decisions.

## Evidence

### First real PX4/SITL log

- IMU: 66,247 samples
- GNSS: 8,041 samples
- IMU gaps: 18
- GNSS gaps: 1
- GNSS stale: 1
- Duplicates: 0
- Out-of-order: 0
- Final state: NOMINAL

### Second independent log

- Source: `run_01.ulg`
- IMU / `sensor_combined`: 27,010 samples
- GNSS / `vehicle_gps_position`: 3,276 samples
- IMU gaps > 8 ms: 1
- GNSS gaps > 64 ms: 0
- Largest reported second-log IMU gap: 12,000 us
- GNSS stale: not evaluated by the gap-only validation script

### Timestamp field audit

The second log was audited for `timestamp` and `timestamp_sample`:

| Topic | timestamp | timestamp_sample |
|---|---|---|
| sensor_combined | YES | NO |
| vehicle_gps_position | YES | YES |
| vehicle_attitude | YES | YES |

This confirms that field availability is topic-specific and must not be assumed uniformly.

## Sign-off statement

**Person H approves the Week 4 specification, measured evidence, second-log gap validation, and timestamp-field audit as the current project baseline.**

This sign-off does **not** freeze final RTL requirements or deployment hardware selection. Those remain conditional on the additional evidence and architecture decisions explicitly listed above.

**Signed by:** Person H  
**Sign-off date:** 2026-08-26  
**Decision:** APPROVED FOR WEEK 4 BASELINE

---

**Integration note (Person D, 2026-08-26):** unlike the prior bundle's
sign-off doc (`docs/hardware_decision_signoff.md`, kept as-is for the
record), this one has its fields genuinely populated rather than left
as a blank template — treating this as the real sign-off.

A caveat was flagged here initially: this document signs off in part on
"second-log gap validation" (§Evidence, "Second independent log"), and
`docs/second_log_validation.md` as originally received showed its
source as `run_01.ulg` — not a genuinely second flight. **Update
(2026-08-26): resolved.** The user separately supplied the actual raw
`.ulg` behind H's *first*-log evidence in this same document
(`16_11_38.ulg`), which D independently verified from raw data via
`scripts/validate_ulog_thresholds.py` — exact match to the numbers
here. Combined with `run_01.ulg` (a genuinely different, extensively-
scrutinized flight elsewhere in this project), two-flight threshold
coverage is now real, not just labeled. See
`docs/second_log_validation.md`'s 2026-08-26 update for the full
picture. This sign-off's evidence basis stands.
