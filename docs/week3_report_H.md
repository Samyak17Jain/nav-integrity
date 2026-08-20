# Person H — Week 3 Report
## Hardware / Embedded / Future Chip Boundary

## 1. Objective

Week 3 objective:

1. Map PX4 ULog fields to future hardware inputs.
2. Measure real message rates from PX4 SITL.
3. Identify information not observed through the current plain MAVLink
   telemetry stream.
4. Define a future integrity-coprocessor boundary only where supported
   by measured data.

## 2. Experimental setup

- PX4 SITL
- Gazebo simulation
- QGroundControl
- PX4 ULog flight recording
- ULog → CSV conversion
- QGroundControl MAVLink Inspector
- teammate-supplied ULog used for additional field mapping

The Person H flight log duration was approximately 3 min 56 s and
`ulog_info` reported no ULog dropouts.

## 3. PX4 ULog measurement

### Main rates

| Topic | Measured nominal/observed rate |
|---|---:|
| `sensor_combined` | 250 Hz |
| `sensor_gps` | ~1.008 Hz |
| `vehicle_gps_position` | 31.25 Hz |
| `vehicle_attitude` | 250 Hz nominal |
| `vehicle_local_position` | 125 Hz nominal |
| `estimator_innovations` | ~125 Hz observed |
| `estimator_innovation_variances` | ~125 Hz observed |
| `estimator_innovation_test_ratios` | ~125 Hz observed |
| `estimator_status` | ~125 Hz observed |
| `ekf2_timestamps` | 250 Hz nominal |

## 4. Timing observations

### IMU

`sensor_combined` showed:

- median Δt = 4000 us
- mean Δt = 4004.06 us
- min Δt = 4000 us
- max Δt = 32000 us
- 0 non-increasing timestamps

Most intervals were 4000 us, but occasional longer intervals were
observed.

These are timing anomalies relative to the nominal cadence; they are not
automatically classified as sensor failures.

### GNSS

`sensor_gps`:

- median Δt = 992000 us
- approximate rate = 1.008 Hz
- no non-increasing timestamps

`vehicle_gps_position`:

- median Δt = 32000 us
- approximate rate = 31.25 Hz
- no non-increasing timestamps

The two topics therefore have different publication behavior and remain
separate in the mapping.

### Estimator timestamps

`estimator_innovations`:

- publication `timestamp`: median Δt = 8000 us
- publication `timestamp`: one non-increasing interval
- `timestamp_sample`: median Δt = 8000 us
- `timestamp_sample`: minimum 4000 us
- `timestamp_sample`: maximum 40000 us
- `timestamp_sample`: no non-increasing values

This demonstrates why publication timestamp and sample timestamp must be
treated as separate fields.

## 5. Field mapping

The mapping identifies candidate inputs for:

- IMU timestamp and timing fields
- GNSS timestamp and quality fields
- attitude timestamps
- local-position validity
- GNSS position/velocity innovations
- innovation variance
- innovation test ratios
- estimator status
- GNSS estimator checks
- GNSS estimator-aid source data

Final internal field names remain TBD until team integration review.

## 6. MAVLink comparison

QGroundControl's MAVLink Inspector showed standard telemetry including:

- `GPS_RAW_INT`
- `ATTITUDE`
- `ATTITUDE_QUATERNION`
- `GLOBAL_POSITION_INT`
- `LOCAL_POSITION_NED`
- `ESTIMATOR_STATUS`
- `ESTIMATOR_SENSOR_FUSION_STATUS`
- `GNSS_INTEGRITY`

Therefore MAVLink already exposes useful navigation and high-level
integrity information.

However, the detailed PX4 estimator/uORB data found in the ULog, such as
source-specific innovation, innovation variance, test ratio,
`time_last_fuse`, `innovation_rejected`, and `fused`, was not observed as
individual messages in the supplied plain MAVLink Inspector list.

The correct conclusion is "not observed in the current plain MAVLink
stream", not "MAVLink can never carry the information."

## 7. Hardware implication

Internal PX4 rates and MAVLink telemetry rates are different.

Examples:

- `vehicle_attitude`: ~250 Hz in ULog vs ~53.7 Hz `ATTITUDE` in QGC
- `vehicle_local_position`: ~125 Hz in ULog vs ~50.6 Hz `LOCAL_POSITION_NED`
- `sensor_gps`: ~1.008 Hz in ULog vs ~5.2–5.8 Hz `GPS_RAW_INT`

Therefore the future integrity monitor should not use GCS MAVLink rates
as the definition of internal PX4 sensor timing.

## 8. Candidate hardware boundary

The measured data supports a:

**Timestamp + Stream Health Monitor**

Candidate functions:

- per-stream timing profile
- timestamp capture
- Δt calculation
- gap detection
- duplicate/non-increasing detection
- out-of-order detection
- stale GNSS detection
- health/fault counters
- compact integrity status

A richer onboard interface may be justified if detailed estimator-aid
information is required at runtime.

## 9. Limitations

- Results are from the analyzed PX4 SITL log and are not universal PX4
  rate guarantees.
- Timing anomalies are not automatically sensor faults.
- MAVLink absence in the inspected stream does not prove protocol-level
  impossibility.
- Final thresholds and internal field names remain TBD.
- Final MCU/FPGA/PCB selection is outside this Week 3 measurement scope.

## 10. Week 3 conclusion

The Week 3 objective was achieved at the measurement and hardware-boundary
definition level.

The main hardware finding is that the future integrity monitor should be
designed around measured, stream-specific PX4 timing and should not assume
that the lower-rate GCS MAVLink telemetry contains all estimator-level
information available internally in PX4.
