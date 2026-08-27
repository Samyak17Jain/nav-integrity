# Frozen v0 Estimator Interface

This document specifies the frozen interface and data contract for the 2D Extended Kalman Filter (`run_estimator`) as of Month 1 close.

### Function

```python
run_estimator(
    imu_df,
    gnss_df,
    dt,
    accel_noise_std=0.05,
    gnss_noise_std=1.5,
    bias_noise_std=0.01,
) -> estimate_df
```

### IMU input

Required columns:

| Column | Type | Unit | Frame | Meaning |
|---|---|---|---|---|
| `t` | float | seconds | monotonic timeline | Sample time |
| `ax` | float | m/s² | body frame | Body-X acceleration |
| `ay` | float | m/s² | body frame | Body-Y acceleration |

The current estimator does not use `gz`. `gz` remains reserved for a
future orientation upgrade.

### GNSS input

Required columns:

| Column | Type | Unit | Frame | Meaning |
|---|---|---|---|---|
| `t` | float | seconds | monotonic timeline | GNSS measurement time |
| `x` | float | metres | NED | North position |
| `y` | float | metres | NED | East position |

Optional schema fields:

- `valid`.
- `hdop`.
- `sat_count`.

These fields exist but are not currently used by the estimator.

### Timestamp alignment

GNSS timestamps must match the corresponding IMU timeline at rows where
a GNSS fix exists.

The adapter shall not silently shift GNSS timestamps to make them match.
Any interpolation, nearest-row matching, or tolerance policy shall be
documented and tested.

### Fixed timestep

`dt` is a scalar float representing the fixed IMU timestep in seconds.

The current estimator assumes a fixed IMU timestep. Variable timing,
dropouts, and timestamp gaps are not yet fully represented by the
estimator input contract.

### Output

The estimator returns one output row for every IMU row.

Required output columns:

| Column | Meaning |
|---|---|
| `t` | Timestamp copied from the IMU timeline |
| `est_x` | Estimated North position |
| `est_y` | Estimated East position |
| `est_vx` | Estimated North velocity |
| `est_vy` | Estimated East velocity |
| `est_bax` | Estimated X acceleration bias |
| `est_bay` | Estimated Y acceleration bias |
| `cov_trace` | Scalar uncertainty summary |
| `innovation_norm` | NIS at GNSS-update rows; NaN otherwise |
| `state` | Currently `"TRUSTED"` placeholder |
| `reason` | Currently empty-string placeholder |

### Implementation Status & Resolved Boundaries

**Integration note (Person D, 2026-08-27):** merged from `origin/person_n`
after independently rerunning the code, not just reading the diff. This
section originally claimed both `state` *and* `reason` were "Resolved" as
one bullet. `state` is: `src.integrity_monitor.apply_monitor_state()`
genuinely overwrites the `run_estimator()` placeholder with a real
`TRUSTED`/`DEGRADED`/`UNTRUSTED`/`LOST` trust state (verified live —
`gnss_jump_5m` correctly transitions to `DEGRADED` then `UNTRUSTED` at
t=15.20s, 0.20s after the 15.0s fault onset). `reason` is not: it is
hardcoded to `""` in `ekf.py:362` and `apply_monitor_state()` never writes
to that column at all — no reason-code string is emitted anywhere in the
codebase. Split into two bullets below to reflect that; the output table
above (unchanged) was already correct about `reason` remaining a
placeholder.

The original Week 1 limitations have been resolved as follows for the frozen v0 release:
*   **Body-to-NED Rotation**: Resolved. Raw body-frame accelerometer values are rotated into the NED world frame using the SLERP-interpolated quaternion (from the `vehicle_attitude` stream) in the conversion layer before being consumed by the estimator.
*   **Fault Gating**: Resolved. A chi-square test on the Normalized Innovation Squared (NIS) is active in the EKF update step to reject outlier updates.
*   **State field**: Resolved. `state` is populated at the boundary by the deterministic rule-based and CUSUM integrity monitor (`apply_monitor_state()`).
*   **Reason field**: Not resolved. `reason` remains a hardcoded empty-string placeholder end to end — no reason-code logic exists yet in `src/ekf.py` or `src/integrity_monitor.py`. Needed before any customer-facing reason code (e.g. the envelope reason codes below) can actually be emitted.
*   **Timing Gaps & Variable-Rate**: Resolved. Clock differences and timing mismatches are resolved using a nearest-neighbor matching search with configurable tolerance.

### Remaining Architectural Constraints (2D EKF v0)
*   **No 3D/Altitude Estimation**: The EKF tracks horizontal position ($p_x, p_y$) and velocity ($v_x, v_y$) only. Vertical/altitude components are out of scope.
*   **No Gyro Fusion / Attitude Estimation**: Gyroscope yaw rate (`gz`) is not fused in the 2D state vector. The attitude used for body-to-world rotation is sourced from PX4's own attitude estimate.
*   **Fixed IMU Time Step (`dt`)**: The estimator assumes a constant step size `dt`. Gaps are handled by dropouts in the conversion layer rather than dynamic time-step integration inside the EKF matrix propagation equations.