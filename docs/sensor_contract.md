# Sensor Contract v1

## 1. Purpose

This document defines the interface between PX4 sensor data and the
software navigation-integrity observer.

The contract defines:

- Sensor fields.
- Units.
- Coordinate frames.
- Timestamp meaning.
- Quality information.
- Validity rules.
- Error behaviour.

## 2. Sensor streams

The initial contract contains:

- IMU stream.
- GNSS stream.
- Stream-health metadata.

The observer shall not depend on undocumented fields or implicit unit
conversions.

## 3. IMU sample

The internal IMU sample shall contain:

```text
timestamp_ns
accel_mps2[2]
gyro_radps[2]
valid
sequence
source_topic
source_instance
```

### 3.1 IMU units

Acceleration:

```text
metres per second squared
```

Angular velocity:

```text
radians per second
```

Timestamp:

```text
nanoseconds since system boot
```

### 3.2 IMU frame

Acceleration and angular velocity are proposed to be expressed in the
body frame:

```text
+x: forward
+y: right
+z: down
```

The final frame shall be confirmed against the selected PX4 topic.

### 3.3 IMU data meaning

The contract shall specify whether acceleration is:

- Raw acceleration.
- Calibrated acceleration.
- Specific force.
- Gravity-compensated linear acceleration.

The observer shall not assume one meaning without documentation.

## 4. GNSS sample

The internal GNSS sample shall contain:

```text
timestamp_ns
latitude_deg
longitude_deg
altitude_m
velocity_ned_mps
fix_type
num_sats
hdop
vdop
valid
sequence
source_topic
source_instance
```

Optional fields may be represented as `None` when unavailable.

### 4.1 GNSS position units

Latitude:

```text
degrees
```

Longitude:

```text
degrees
```

Altitude:

```text
metres
```

The altitude reference shall be documented as either:

- WGS84 ellipsoid height.
- Mean sea level.
- AMSL.
- Another explicitly identified reference.

### 4.2 GNSS velocity units

Velocity:

```text
metres per second
```

Preferred frame:

```text
NED
```

The frame must be preserved if the source provides a different frame.

### 4.3 GNSS quality fields

The following quality fields shall be preserved where available:

- Fix type.
- Number of satellites.
- HDOP.
- VDOP.
- Horizontal accuracy.
- Vertical accuracy.
- Velocity accuracy.
- NED velocity validity.

A GNSS sample may be present but unsuitable for navigation use. For
example, a sample may have a poor fix or poor dilution-of-precision
value. Presence and quality shall therefore be represented separately.

## 5. Timestamp rules

All internal timestamps shall use:

```text
uint64 nanoseconds since boot
```

PX4 microsecond timestamps shall be converted by:

```text
timestamp_ns = timestamp_us * 1000
```

The timestamp shall represent the measurement time whenever the source
provides that information.

Publication time and measurement time shall be stored separately when
both are available.

## 6. Validity rules

A sample shall be marked invalid when:

- Required fields are missing.
- A numeric field is NaN or infinite.
- A timestamp is missing or invalid.
- A timestamp moves backward.
- A required value is outside the allowed range.
- The source explicitly marks the sample invalid.

Invalid samples shall not be silently passed to the observer as valid
samples.

## 7. Missing-data behaviour

When an IMU sample is missing:

- The missing interval shall be detected.
- The observer shall receive an IMU-gap indication.
- No fabricated IMU value shall be created by default.

When a GNSS sample is missing:

- The last valid GNSS sample may be retained temporarily.
- The retained value shall be marked stale.
- The observer shall receive the GNSS age.
- The stale value shall not be presented as a new measurement.

## 8. Out-of-order behaviour

When a sample timestamp is earlier than the previous accepted timestamp:

- Reject the sample by default.
- Do not update the last accepted timestamp.
- Increment the out-of-order counter.
- Set the stream-health flag.
- Preserve diagnostic information.

## 9. Range checks

Initial range checks shall include:

### IMU

- Three acceleration components exist.
- Three gyroscope components exist.
- All values are finite.
- Values are within configured physical limits.
- Timestamp is valid.

### GNSS

- Latitude is between -90 and +90 degrees.
- Longitude is between -180 and +180 degrees.
- Position values are finite.
- Velocity values are finite when present.
- Satellite count is non-negative.
- DOP values are positive when present.
- Fix type is a supported value.

The exact physical limits shall be reviewed and configured rather than
hidden inside code.

## 10. Stream-health information

The observer shall be able to receive:

```text
imu_valid
imu_gap
imu_stale
imu_out_of_order
imu_invalid_value
imu_dropped_count
imu_last_timestamp_ns

gnss_valid
gnss_gap
gnss_stale
gnss_out_of_order
gnss_invalid_value
gnss_dropped_count
gnss_last_timestamp_ns
```

## 11. Source traceability

Each converted sample should preserve:

```text
source_topic
source_instance
source_timestamp_us
source_message_version
```

This allows a software result to be traced back to the original PX4
field and log stream.

## 12. PX4 mapping

The exact PX4 mapping shall be recorded in a separate document.

The mapping must specify:

- PX4 topic.
- PX4 field.
- Source unit.
- Source frame.
- Source timestamp.
- Conversion.
- Availability.
- Quality interpretation.

Raw GNSS data shall not be replaced with fused estimator output without
an explicit design decision.

## 13. Verification requirements

The contract shall be verified using:

- Valid IMU samples.
- Valid GNSS samples.
- Invalid numeric values.
- Invalid coordinates.
- Backward timestamps.
- Duplicate timestamps.
- Large timestamp gaps.
- Missing GNSS samples.
- Poor GNSS quality.
- PX4 timestamp conversion.

## 14. Current status

This is version 1 of the proposed contract.

The following items require review:

- Final coordinate-frame convention.
- Exact PX4 topics.
- Exact field-to-field mapping.
- Physical range limits.
- IMU acceleration meaning.
- GNSS altitude reference.
- Gap and staleness thresholds.
