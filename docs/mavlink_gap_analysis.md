# Plain MAVLink vs PX4 ULog — Week 3

## 1. Purpose

Determine which navigation/integrity information is visible through the
plain MAVLink telemetry stream inspected in QGroundControl and which
detailed PX4 estimator information was present in the ULog but was not
observed as individual MAVLink messages.

## 2. QGroundControl MAVLink Inspector observations

The supplied QGroundControl screenshots showed:

- `GPS_RAW_INT` ~5.2–5.8 Hz
- `ATTITUDE` ~53.7 Hz
- `ATTITUDE_QUATERNION` ~53.7 Hz
- `ATTITUDE_TARGET` ~53.7 Hz
- `GLOBAL_POSITION_INT` ~53.7 Hz
- `LOCAL_POSITION_NED` ~50.6 Hz
- `POSITION_TARGET_LOCAL_NED` ~50.6 Hz
- `ESTIMATOR_STATUS` ~0.2 Hz
- `ESTIMATOR_SENSOR_FUSION_STATUS` ~0.2 Hz
- `GNSS_INTEGRITY` ~1.0 Hz
- `SYS_STATUS`
- `HOME_POSITION`
- other normal vehicle/telemetry messages

These are observed telemetry rates in the current QGC session. They are
not the internal PX4 uORB rates.

## 3. Information definitely visible through the inspected MAVLink stream

At the message level, the screenshots demonstrate access to:

- raw GPS message(s)
- global position
- local position
- attitude
- attitude quaternion
- high-level estimator status
- estimator sensor-fusion status
- GNSS integrity status

Therefore the project must NOT claim that MAVLink contains no integrity
information.

## 4. Detailed PX4 information observed in the ULog

The supplied SITL logs contain richer PX4/uORB estimator information,
including:

- `estimator_innovations`
- `estimator_innovation_variances`
- `estimator_innovation_test_ratios`
- `estimator_aid_src_gnss_pos`
- `estimator_aid_src_gnss_vel`
- `estimator_aid_src_gnss_hgt`
- `estimator_gps_status`
- `estimator_event_flags`
- `ekf2_timestamps`
- `timestamp_sample`
- `time_last_fuse`
- `innovation_rejected`
- `fused`
- source-specific innovation/variance/test-ratio fields

These detailed fields were not observed as individual messages in the
plain MAVLink Inspector list supplied for this analysis.

## 5. Engineering conclusion

The evidence supports the following statement:

> The current plain MAVLink telemetry stream provides useful navigation
> and high-level integrity information, but the PX4 ULog contains
> additional detailed estimator/uORB timing and GNSS-aid information
> that was not observed individually in the inspected MAVLink stream.

This is a stronger and safer statement than saying the information is
"impossible through MAVLink."

## 6. Important qualification

"Not observed in plain MAVLink" does NOT mean "MAVLink can never carry
this information."

PX4 can configure or add MAVLink streams. A future implementation could
also use an onboard interface or custom message.

The Week 3 hardware conclusion is therefore:

> If the integrity monitor requires detailed estimator-aid information
> at runtime, relying only on the currently observed GCS MAVLink stream
> is insufficient. An onboard PX4/uORB-side interface or deliberately
> defined additional telemetry path should be evaluated.

## 7. Why this matters for Person H

Measured internal PX4 rates and observed QGC MAVLink rates differ:

- `vehicle_attitude` ULog: ~250 Hz
- QGC `ATTITUDE`: ~53.7 Hz
- `vehicle_local_position` ULog: ~125 Hz
- QGC `LOCAL_POSITION_NED`: ~50.6 Hz
- `sensor_gps` ULog: ~1.008 Hz
- QGC `GPS_RAW_INT`: ~5.2–5.8 Hz

Therefore, a high-rate onboard stream-health monitor should not use
QGC MAVLink rates as the definition of internal PX4 sensor timing.
