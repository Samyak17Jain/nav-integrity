# PX4 ULog → Future Integrity Hardware Mapping

## 1. Purpose

Map measured PX4 ULog/uORB fields to candidate inputs for the future
timestamp and stream-integrity monitor.

The mapping is intentionally limited to information relevant to the
Person H hardware boundary. It does not imply that all logged fields must
be implemented in hardware.

Final internal field names remain `TBD` until the team freezes the shared
interface.

---

## 2. IMU

### Source topic: `sensor_combined`

| PX4 field | Meaning | Candidate internal name | Unit | Frame/status note |
|---|---|---|---|---|
| `timestamp` | Message/sample timestamp used by the topic | `imu_timestamp_us` | us | Preserve source timestamp |
| `gyro_rad[0:2]` | 3-axis angular rate | `imu_gyro_rad_s[3]` | rad/s | Axis convention must be confirmed with team frame contract |
| `gyro_integral_dt` | Gyro integration interval | `imu_gyro_dt_us` | us | Useful for timing consistency |
| `accelerometer_m_s2[0:2]` | 3-axis acceleration | `imu_accel_m_s2[3]` | m/s² | Axis convention must be confirmed |
| `accelerometer_integral_dt` | Accel integration interval | `imu_accel_dt_us` | us | Useful for timing consistency |
| `gyro_clipping` | Gyro clipping indication | `imu_gyro_clip` | flag | Candidate health input |
| `accelerometer_clipping` | Accelerometer clipping indication | `imu_accel_clip` | flag | Candidate health input |
| `accel_calibration_count` | Accel calibration counter | `imu_accel_cal_count` | count | Optional health/configuration input |
| `gyro_calibration_count` | Gyro calibration counter | `imu_gyro_cal_count` | count | Optional health/configuration input |

Measured nominal cadence: ~250 Hz.

---

## 3. GNSS sensor

### Source topic: `sensor_gps`

Relevant measured fields:

| PX4 field | Meaning | Candidate internal name | Unit |
|---|---|---|---|
| `timestamp` | GNSS message timestamp | `gnss_timestamp_us` | us |
| `timestamp_time_relative` | Relative timing field | `gnss_timestamp_relative_us` | us |
| `latitude_deg` | Latitude | `gnss_lat_deg` | deg |
| `longitude_deg` | Longitude | `gnss_lon_deg` | deg |
| `altitude_msl_m` | MSL altitude | `gnss_alt_msl_m` | m |
| `altitude_ellipsoid_m` | Ellipsoid altitude | `gnss_alt_ellipsoid_m` | m |
| `vel_n_m_s` | North velocity | `gnss_vel_n_m_s` | m/s |
| `vel_e_m_s` | East velocity | `gnss_vel_e_m_s` | m/s |
| `vel_d_m_s` | Down velocity | `gnss_vel_d_m_s` | m/s |
| `fix_type` | GNSS fix classification | `gnss_fix_type` | enum |
| `satellites_used` | Satellites used | `gnss_satellites` | count |
| `hdop` | Horizontal dilution | `gnss_hdop` | unitless |
| `vdop` | Vertical dilution | `gnss_vdop` | unitless |
| `eph` | Horizontal position error metric | `gnss_eph_m` | m |
| `epv` | Vertical position error metric | `gnss_epv_m` | m |
| `jamming_state` | Jamming state | `gnss_jamming_state` | enum |
| `spoofing_state` | Spoofing state | `gnss_spoofing_state` | enum |
| `authentication_state` | Authentication state | `gnss_auth_state` | enum |
| `vel_ned_valid` | NED velocity validity | `gnss_vel_ned_valid` | bool |

Measured cadence: ~1.008 Hz.

---

## 4. Vehicle GPS stream

### Source topic: `vehicle_gps_position`

This topic is kept separate from `sensor_gps`.

Measured cadence: ~31.25 Hz.

**Resolved (Person D, 2026-08-26): `vehicle_gps_position` is the project's
canonical GNSS topic.** `src/px4_adapter.py` already used it for the real
estimator pipeline, and `docs/px4_measured_topics.md` §5 confirms from
real log data that it carries every field the hardware-mapping layer
needs (`hdop`, `vdop`, `fix_type`, `satellites_used`, `jamming_state`,
`spoofing_state`, `authentication_state`, `vel_ned_valid`, `eph`, `epv`)
- it is not a stripped-down "fused" stream missing receiver-health
fields, contrary to what this section originally implied. `sensor_gps`
remains a real, separately measured topic (§3 above, ~1.008 Hz vs.
`vehicle_gps_position`'s ~31.25 Hz) but is not used anywhere in this
codebase going forward. `src/integrity_observer/px4_mapping.py`'s
`FIELD_MAP` updated to match (previously `sensor_gps`, now
`vehicle_gps_position`), closing the one place code and pipeline
disagreed.

---

## 5. Attitude

### Source topic: `vehicle_attitude`

| PX4 field | Candidate internal name | Unit |
|---|---|---|
| `timestamp` | `attitude_timestamp_us` | us |
| `timestamp_sample` | `attitude_sample_timestamp_us` | us |
| `q[0:3]` | `attitude_quaternion[4]` | unitless |

Measured nominal publication cadence: ~250 Hz.

The analyzed CSV contained repeated publication timestamps. These are
recorded as a timing-integrity observation and are not automatically
classified as a sensor fault.

---

## 6. Local position

### Source topic: `vehicle_local_position`

Relevant candidate fields:

| PX4 field | Candidate internal name | Unit |
|---|---|---|
| `timestamp` | `local_pos_timestamp_us` | us |
| `timestamp_sample` | `local_pos_sample_timestamp_us` | us |
| `x`, `y`, `z` | `local_pos_ned_m[3]` | m |
| `vx`, `vy`, `vz` | `local_vel_ned_m_s[3]` | m/s |
| `xy_valid` | `local_xy_valid` | bool |
| `z_valid` | `local_z_valid` | bool |
| `v_xy_valid` | `local_vxy_valid` | bool |
| `v_z_valid` | `local_vz_valid` | bool |
| `dead_reckoning` | `local_dead_reckoning` | bool |

Measured nominal cadence: ~125 Hz.

Frame mapping must follow the team's existing NED convention. Do not
rename axes without the team frame contract.

---

## 7. EKF innovations

### Source topic: `estimator_innovations`

| PX4 field | Meaning | Candidate internal name |
|---|---|---|
| `timestamp` | publication timestamp | `ekf_timestamp_us` |
| `timestamp_sample` | sample timestamp | `ekf_sample_timestamp_us` |
| `gps_hvel[0:1]` | GNSS horizontal velocity innovations | `gps_vel_innovation[2]` |
| `gps_vvel` | GNSS vertical velocity innovation | `gps_vvel_innovation` |
| `gps_hpos[0:1]` | GNSS horizontal position innovations | `gps_pos_innovation[2]` |
| `gps_vpos` | GNSS vertical position innovation | `gps_vpos_innovation` |

The innovation values are estimator-derived quantities, not raw GNSS
measurements.

Measured publication cadence: ~125 Hz observed from median timestamp
interval.

---

## 8. Innovation variance and test ratio

### Sources

- `estimator_innovation_variances`
- `estimator_innovation_test_ratios`

The field layout mirrors the innovation categories. The GNSS-relevant
candidate fields are:

- `gps_hvel[0:1]`
- `gps_vvel`
- `gps_hpos[0:1]`
- `gps_vpos`

Candidate internal names:

- `gps_vel_innovation_variance`
- `gps_pos_innovation_variance`
- `gps_vel_test_ratio`
- `gps_pos_test_ratio`

These are high-value integrity indicators if the final architecture
requires estimator-level information.

---

## 9. GNSS estimator aid sources

The teammate-supplied ULog contains the richer estimator-aid source
topics:

- `estimator_aid_src_gnss_pos`
- `estimator_aid_src_gnss_vel`
- `estimator_aid_src_gnss_hgt`

The ULog format in that log contains fields including:

### GNSS position aid

- `timestamp`
- `timestamp_sample`
- `time_last_fuse`
- `device_id`
- `observation[2]`
- `observation_variance[2]`
- `innovation[2]`
- `innovation_filtered[2]`
- `innovation_variance[2]`
- `test_ratio[2]`
- `test_ratio_filtered[2]`
- `estimator_instance`
- `innovation_rejected`
- `fused`

### GNSS velocity aid

- `timestamp`
- `timestamp_sample`
- `time_last_fuse`
- `device_id`
- `observation[3]`
- `observation_variance[3]`
- `innovation[3]`
- `innovation_filtered[3]`
- `innovation_variance[3]`
- `test_ratio[3]`
- `test_ratio_filtered[3]`
- `estimator_instance`
- `innovation_rejected`
- `fused`

### GNSS height aid

Same general estimator-aid structure, with scalar observation/
innovation/variance/test-ratio fields.

These are candidates for a richer integrity interface. They should not
be duplicated in hardware unless the team confirms they are required.

---

## 10. Estimator status

### Source topic: `estimator_status`

Relevant fields observed in the supplied ULog schema include:

- `filter_fault_flags`
- `pos_horiz_accuracy`
- `pos_vert_accuracy`
- `hdg_test_ratio`
- `vel_test_ratio`
- `pos_test_ratio`
- `hgt_test_ratio`
- `time_slip`
- `gps_check_fail_flags`
- `solution_status_flags`
- `health_flags`
- `timeout_flags`
- pre-flight innovation failure flags

These are candidate high-level integrity/status inputs.

---

## 11. GNSS estimator status

### Source topic: `estimator_gps_status`

Relevant fields include:

- `checks_passed`
- `check_fail_gps_fix`
- `check_fail_min_sat_count`
- `check_fail_max_pdop`
- `check_fail_max_horz_err`
- `check_fail_max_vert_err`
- `check_fail_max_spd_err`
- `check_fail_max_horz_drift`
- `check_fail_max_vert_drift`
- `check_fail_max_horz_spd_err`
- `check_fail_max_vert_spd_err`
- `check_fail_spoofed_gps`

These are particularly useful as a high-level GNSS health input.

---

## 12. Timestamp contract

The future monitor should preserve, where available:

1. message/publication timestamp
2. underlying sample timestamp

They must not be silently substituted for one another.

The analyzed estimator innovation data demonstrated that publication
`timestamp` and `timestamp_sample` can have different behavior.

---

## 13. Final interface status

The internal names in this document are **candidate names**, not the
team's final API.

Before implementation:

- Person N/team must confirm internal field names.
- Person N/team must confirm NED axis convention.
- Unit conversions must be frozen.
- Timestamp semantics must be frozen.
- Required vs optional fields must be agreed.
