# PX4 Measured Topics (Week 3, first real SITL log)

## 1. Status

Real measurement, not assumption. Source: `gz_x500` SITL run,
2026-08-17, two logs generated (`07_15_53.ulg` 17MB, `07_18_49.ulg`
72MB). Findings below are from `07_18_49.ulg`.

This replaces every "TBD"/assumed rate in `docs/data_rate_budget.md`
and `docs/sensor_contract.md` with a measured value from a real PX4
instance, and resolves several open questions in
`docs/hw_sw_partition_v0.md` and `docs/coordinate_frames.md`.

---

## 2. Selected topics for the pipeline

| Role | Topic | Why |
|---|---|---|
| IMU input | `sensor_combined` | Raw accel + gyro, single combined topic, highest-rate IMU source available |
| GNSS input | `vehicle_gps_position` | Lat/lon/alt/velocity + full quality fields (hdop, vdop, fix_type, satellites_used, jamming/spoofing flags) |
| Validation truth (SITL only) | `vehicle_local_position_groundtruth` | Simulated ground truth, not available on real hardware, but valuable for validating the EKF against a known-correct answer during development |

Other topics exist (`estimator_innovations`, `estimator_status_flags`,
`vehicle_local_position`, etc.) and are noted below for later use but
are not part of the Week 3 ingestion path.

---

## 3. Measured rates (correcting the synthetic-data assumption)

| Stream | Assumed (from synthetic `data_rate_budget.md`) | Measured (real PX4 SITL) |
|---|---:|---:|
| IMU | 50 Hz | **~244 Hz** (`sensor_combined`) |
| GNSS | 5 Hz | **~30 Hz** (`vehicle_gps_position`) |

This is a significant gap - roughly 5x for IMU, 6x for GNSS. The
throughput/FIFO-margin numbers in `data_rate_budget.md` §11-13 (based
on 50/5 Hz with a 2x margin) are now known to understate real
requirements and need revising before they're treated as final.

Flagging this as a decision point for the team rather than silently
updating the budget doc myself - the margin policy is H's call.

---

## 4. `sensor_combined` - field mapping

```text
Fields: timestamp, gyro_rad[0..2], gyro_integral_dt,
        accelerometer_timestamp_relative, accelerometer_m_s2[0..2],
        accelerometer_integral_dt, accelerometer_clipping,
        gyro_clipping, accel_calibration_count, gyro_calibration_count
```

Confirmed from real data:

- `timestamp` is in **microseconds** (consecutive rows: 6796000 ->
  6800000, a 4000us gap, matching `gyro_integral_dt: 4000` exactly).
  Validates the `timestamp_ns = timestamp_us * 1000` conversion assumed
  in `docs/timestamp_contract.md` §3.
- `accelerometer_m_s2[2]` (z, down) reads approximately -9.80 at rest.
  This confirms the IMU acceleration is **raw specific force, not
  gravity-compensated** - resolves the open question in
  `docs/coordinate_frames.md` §14 and `docs/sensor_contract.md` §3.3.
- `gyro_rad[0..2]` is in rad/s, body frame, matching the sensor
  contract's proposed units.
- Body frame ordering from PX4 is `[roll, pitch, yaw]`-axis order for
  gyro (x, y, z), i.e. `gyro_rad[2]` is yaw rate - maps directly to
  `interfaces.py`'s `ImuSample.gyro_z_radps`.

### Mapping to `interfaces.py::ImuSample`

```text
timestamp_ns      = sensor_combined.timestamp * 1000
accel_body_mps2   = (sensor_combined.accelerometer_m_s2[0],
                      sensor_combined.accelerometer_m_s2[1])  # forward, right
gyro_z_radps      = sensor_combined.gyro_rad[2]
source_topic       = "sensor_combined"
source_instance     = 0
```

Note: this drops the z/down accel component and the x/y gyro
components, consistent with the project's 2D-only scope
(`docs/coordinate_frames.md` §1, §13).

---

## 5. `vehicle_gps_position` - field mapping

```text
Fields: timestamp, timestamp_sample, latitude_deg, longitude_deg,
        altitude_msl_m, altitude_ellipsoid_m, time_utc_usec,
        device_id, s_variance_m_s, c_variance_rad, eph, epv, hdop,
        vdop, noise_per_ms, jamming_indicator, vel_m_s, vel_n_m_s,
        vel_e_m_s, vel_d_m_s, cog_rad, fix_type, jamming_state,
        spoofing_state, authentication_state, vel_ned_valid,
        satellites_used, ...
```

Confirmed from real data:

- `timestamp` in microseconds, same convention as IMU.
- `vel_n_m_s` / `vel_e_m_s` give NED-frame horizontal velocity
  directly - no conversion needed, maps straight to
  `GnssSample.velocity_ne_mps`.
- `hdop`, `vdop`, `fix_type`, `satellites_used` all present exactly as
  proposed in `docs/sensor_contract.md` §4.3.
- `jamming_indicator`, `jamming_state`, `spoofing_state` also present -
  richer than the current contract anticipated; worth considering for
  future integrity-monitor input once the basic pipeline is proven.
- `latitude_deg`/`longitude_deg` are plain degrees (not scaled
  integers) on newer PX4 builds. **This does not hold across PX4
  versions** - confirmed 2026-08-31 (Person D) against 5 real public
  PX4 logs pulled from `logs.px4.io`: 4 of 5, including one from
  2025-09, publish the legacy `lat`/`lon` int32 fields (scaled ×1e7)
  instead. `src/px4_adapter.py::load_gnss_samples()` now detects and
  handles both variants - previously this was a hardcoded assumption
  that would `KeyError` on the legacy schema, which is what most
  real-world PX4 fleets still run, not just old ones.

### Mapping to `interfaces.py::GnssSample`

```text
timestamp_ns      = vehicle_gps_position.timestamp * 1000
latitude_deg      = vehicle_gps_position.latitude_deg
longitude_deg     = vehicle_gps_position.longitude_deg
velocity_ne_mps   = (vehicle_gps_position.vel_n_m_s,
                      vehicle_gps_position.vel_e_m_s)
fix_type          = vehicle_gps_position.fix_type
num_sats          = vehicle_gps_position.satellites_used
hdop              = vehicle_gps_position.hdop
vdop              = vehicle_gps_position.vdop
source_topic       = "vehicle_gps_position"
source_instance     = 0
```

Note: `position_ne_m` is left `None` here - local north/east metres
requires a geodetic conversion (lat/lon -> local NE given a reference
origin), which is a separate, second conversion step
(`interfaces.py` -> `data_io.py`), not part of the raw PX4 mapping.

---

## 6. Other topics observed (not used yet, noted for later)

| Topic | Rate | Relevance |
|---|---:|---|
| `estimator_innovations` | ~99.7 Hz | PX4's own innovation values - useful for N's "compare against PX4's estimator" Week 3 task |
| `estimator_innovation_variances` | ~99.7 Hz | Same |
| `estimator_innovation_test_ratios` | ~99.7 Hz | Same - PX4 already computes a normalized test ratio, directly comparable to what N's EKF produces |
| `estimator_status_flags` | ~1 Hz | PX4's own health flags - useful for A's "compare integrity_monitor against PX4 status" task |
| `failsafe_flags` | ~1.9 Hz | Same |
| `vehicle_local_position` | ~123 Hz | PX4's fused local-position estimate (not raw GNSS) |
| `vehicle_local_position_groundtruth` | 50 Hz | SITL-only simulated truth - used for EKF validation, see §2 |

---

## 7. Open items this does NOT resolve

- Real hardware IMU/GNSS rates may differ from SITL simulation rates -
  this data is simulated, not from a physical Pixhawk/GPS receiver.
- Burst/jitter/dropout statistics still unmeasured (§12 of
  `data_rate_budget.md` remains pending) - this log is from a clean
  SITL run with no injected faults.
- `data_rate_budget.md`'s throughput margin (110 tx/s) needs revision
  given the ~5-6x rate gap found here. Not updated by this doc -
  flagged for H to decide the new margin policy.

---

## 8. Provenance

```text
Log file: 07_18_49.ulg (72,186,926 bytes)
Generated: 2026-08-17, gz_x500 SITL target
Inspected with: pyulog, via scripts/inspect_ulog.py and
                scripts/inspect_ulog_fields.py
```
