# PX4 SITL Data-Rate Budget (H, Week 3) — Real PX4 Measurements

**Naming note (added when integrating this into the repo):** renamed
from `data_rate_budget.md` on delivery to avoid overwriting D's existing
`docs/data_rate_budget.md`, which covers the *synthetic-scenario*
baseline (50Hz IMU / 5Hz GNSS, status "PX4 validation pending" as of
Week 1/2). This document supersedes those specific numbers with real
PX4 SITL measurements (250Hz IMU, GNSS split across two topics - see
below) but the two documents haven't been formally reconciled into one
canonical rate-budget doc yet. That's a real, open, unresolved
difference worth a short team conversation, not something to silently
merge.

## 1. Purpose

This document records measured PX4 SITL message timing for the Person H
hardware/integrity work.

The goal is to replace assumed sensor rates with measured values from an
actual PX4 ULog.

## 2. Measured baseline

| PX4 topic | Function | Samples | Duration (s) | Median Δt (us) | Nominal/observed rate | Timestamp note |
|---|---|---:|---:|---:|---:|---|
| `sensor_combined` | IMU | 59089 | 236.592 | 4000 | 250 Hz | Longer intervals observed; no non-increasing timestamps |
| `sensor_gps` | GNSS sensor candidate | 236 | 234.992 | 992000 | 1.008 Hz | No non-increasing timestamps |
| `vehicle_gps_position` | PX4 vehicle GPS stream | 7171 | 236.608 | 32000 | 31.25 Hz | No non-increasing timestamps |
| `vehicle_attitude` | Attitude estimate | 59104 | 236.596 | 4000 | 250 Hz nominal | 172 non-increasing timestamp intervals in CSV |
| `vehicle_local_position` | Fused local position | 29560 | 236.592 | 8000 | 125 Hz nominal | 1 non-increasing interval |
| `estimator_innovations` | EKF innovations | 23657 | 236.592 | 8000 | ~125 Hz observed | 1 non-increasing publication timestamp |
| `estimator_innovation_variances` | Innovation variances | 23657 | 236.592 | 8000 | ~125 Hz observed | 1 non-increasing publication timestamp |
| `estimator_innovation_test_ratios` | Innovation test ratios | 23657 | 236.592 | 8000 | ~125 Hz observed | 1 non-increasing publication timestamp |
| `estimator_status` | Estimator status | 23657 | 236.592 | 8000 | ~125 Hz observed | 1 non-increasing publication timestamp |
| `ekf2_timestamps` | EKF timing | 59104 | 236.592 | 4000 | 250 Hz nominal | No non-increasing timestamps |

## 3. IMU timing observations

`sensor_combined`:

- 59,089 samples
- 236.592 s measured span
- mean Δt = 4004.0617 us
- median Δt = 4000 us
- minimum Δt = 4000 us
- maximum Δt = 32000 us
- 59,047 intervals at 4000 us
- 34 intervals at 8000 us
- 3 intervals at 12000 us
- 1 interval at 16000 us
- 1 interval at 20000 us
- 1 interval at 28000 us
- 1 interval at 32000 us
- 0 non-increasing timestamps

The longer intervals are timing anomalies relative to the nominal 4 ms
cadence. They are not, by themselves, proof of a sensor fault.

## 4. GNSS timing observations

`sensor_gps`:

- 236 samples
- 234.992 s measured span
- mean Δt = 999965.96 us
- median Δt = 992000 us
- minimum Δt = 988000 us
- maximum Δt = 1024000 us
- 0 non-increasing timestamps
- approximate median rate = 1.008 Hz

`vehicle_gps_position`:

- 7171 samples
- 236.608 s measured span
- mean Δt = 32999.72 us
- median Δt = 32000 us
- minimum Δt = 32000 us
- maximum Δt = 36000 us
- 0 non-increasing timestamps
- approximate median rate = 31.25 Hz

These two topics are kept separate. They have different publication
behavior and must not be treated as the same stream.

**Cross-reference (added on integration):** D's shipped
`src/px4_adapter.py` uses `vehicle_gps_position` as `GNSS_TOPIC` for the
actual estimator pipeline - the `sensor_gps` vs `vehicle_gps_position`
comparison this section calls for hasn't happened yet at the team level.

## 5. Estimator timestamp observation

For `estimator_innovations`:

- `timestamp`: median Δt = 8000 us
- `timestamp`: min Δt = 0 us
- `timestamp`: max Δt = 32000 us
- `timestamp`: 1 non-increasing interval
- `timestamp_sample`: median Δt = 8000 us
- `timestamp_sample`: min Δt = 4000 us
- `timestamp_sample`: max Δt = 40000 us
- `timestamp_sample`: 0 non-increasing intervals

Therefore `timestamp` and `timestamp_sample` must not be treated as
interchangeable.

## 6. Hardware implication

The future stream-health monitor should use per-stream timing profiles.
A single global threshold such as "anything above 10 ms is a fault" would
be invalid because the measured streams have very different nominal
cadences:

- IMU / attitude: ~4 ms
- local position / estimator publication: ~8 ms
- vehicle GPS: ~32 ms
- raw GNSS sensor stream: ~1 s

The monitor therefore needs a stream-specific expected interval and
tolerance/health policy.

## 7. Important limitation

These are measured rates for the analyzed PX4 SITL log. They are not
guaranteed PX4 rates for every vehicle, board, parameter set, firmware
version, or workload.

The MAVLink rates shown in QGroundControl are a separate telemetry layer
and should not be substituted for internal uORB/ULog rates.
