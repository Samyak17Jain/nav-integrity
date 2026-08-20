# Our EKF vs. PX4's Own Estimate

Week 3 deliverable: "Compare against PX4's own estimate — document
disagreement, don't claim superiority yet."

## Data

Real PX4 SITL flight, `run_01.ulg`. Full-range yaw (-179.9° to 179.9°,
359.9° range) — the vehicle turned through essentially every possible
heading during the flight. Genuine translational and rotational motion,
not a hover test.

Reproducible via `scripts/compare_against_px4.py <path-to-log>`.
Raw output saved to `experiments/px4_estimate_comparison/`.

## Results

| Comparison | RMSE | Max |
|---|---|---|
| PX4 estimate vs. ground truth | 50.13 cm | 180.74 cm |
| Our EKF vs. PX4 estimate | 866.84 cm | 2395.65 cm |

Matched rows: 24,155 / 27,010 (89.4%).

**Column-naming caveat**: `run_experiment_from_ulog()` reuses the
existing `metrics.json`/`raw_df` schema (`true_x`, `true_y`,
`rmse_pos_m`, etc.) for this comparison by pointing `groundtruth_topic`
at `vehicle_local_position` (PX4's fused estimate) instead of
`vehicle_local_position_groundtruth` (simulated truth). The column names
say "true" but hold PX4's estimate in this run — not ground truth. Don't
quote `experiments/px4_estimate_comparison/metrics.json`'s numbers
without this context.

## Interpretation

**PX4's own estimator is accurate on this flight** — 50cm RMSE against
real ground truth is a normal, healthy result. PX4 is not the source of
the disagreement below.

**Our EKF disagrees with PX4 by roughly 17x more than PX4 disagrees with
ground truth** (866.84cm vs. 50.13cm). If our filter were simply
"somewhat less accurate" than PX4's, disagreement in the tens-of-cm-to-
low-meters range would be expected — comparable to, or a bit above,
PX4's own error. An order-of-magnitude gap on a flight with a full yaw
range points at a structural cause, not ordinary filter noise or tuning.

### Leading hypothesis: unrotated body-frame acceleration

`docs/internal_interfaces.md` documents that IMU acceleration is
expected in the body frame (`[forward, right]`) and requires a yaw
rotation to reach the NED world frame (`[north, east]`) our EKF assumes:
north = cos(yaw) * forward - sin(yaw) * right
east = sin(yaw) * forward + cos(yaw) * right

`src/px4_conversion.py`'s `convert_imu_samples()` does not perform this
rotation — body-frame acceleration is passed through directly into
`ImuMeasurement.ax/ay`. `src/ekf.py`'s own docstring already flags this
as a deliberate Week 1 simplification ("IMU accel is treated as already
expressed in the world/NED frame... fine as long as the platform doesn't
rotate") — valid against synthetic data, which never yaws, but likely
invalid here, where the vehicle yaws through the full compass.

**This is a hypothesis, not a confirmed root cause.** It has not been
isolated from other possible contributors (e.g. gravity compensation,
which is also not applied — `sensor_combined`'s acceleration is
non-gravity-compensated per `docs/px4_raw_vs_fused.md`).

### Suggested follow-up to confirm

Two options, cheapest first:

1. **Correlate existing data**: plot per-timestep disagreement (from
   `raw_data.csv` + `estimate.csv`, already generated) against yaw over
   time for this same flight. A visible correlation between disagreement
   spikes and rapid yaw change would support the hypothesis without a
   new SITL run. (`scripts/plot_disagreement_vs_yaw.py` — not yet run.)
2. **Re-run against a near-zero-yaw log** (e.g. a hover test with <0.1m
   horizontal drift). If the hypothesis is correct, EKF-vs-PX4
   disagreement on that flight should drop dramatically, toward
   something much closer to PX4's own error floor.

## Explicitly not claimed

This document does not claim our EKF is more or less accurate than PX4's
onboard estimator. The disagreement is real and substantial; its root
cause is a strong hypothesis backed by the yaw-range/disagreement
pattern, not yet isolated by a controlled comparison.

## Related findings surfaced during this work

- `load_local_position_df()`'s `require_valid=True` default previously
  assumed `vehicle_local_position_groundtruth`'s `xy_valid` flag is set
  from t=0. On real SITL data, `xy_valid` was `0` for every groundtruth
  sample across multiple logs checked. Flagged to D/H and since fixed:
  `run_experiment_from_ulog()` now auto-defaults
  `reference_require_valid=False` for the groundtruth topic specifically
  (confirmed independently by D/H against a separate real log).