# Internal Interfaces

## Scope

The current implementation is two-dimensional.

Active navigation quantities:

- North position.
- East position.
- North velocity.
- East velocity.
- Yaw.
- Yaw rate.
- Horizontal acceleration.

Vertical position, altitude, roll, pitch, and vertical velocity are
out of scope for the current implementation.

## ImuSample

The internal IMU sample shall contain:

- `timestamp_ns`: integer timestamp in nanoseconds since boot.
- `accel_body_mps2`: two-element vector `[forward, right]`.
- `gyro_z_radps`: yaw rate in radians per second.
- `valid`: boolean validity flag.
- `sequence`: optional source sequence number.
- `source_topic`: optional PX4 topic name.
- `source_instance`: optional PX4 instance number.

The body-frame convention is:

```text
+X: Forward
+Y: Right
```

The current 2D interface uses horizontal acceleration and yaw rate only.

## GnssSample

The internal GNSS sample shall contain:

- `timestamp_ns`: integer timestamp in nanoseconds since boot.
- `latitude_deg`: latitude in degrees.
- `longitude_deg`: longitude in degrees.
- `position_ne_m`: optional local position `[north, east]` in metres.
- `velocity_ne_mps`: optional velocity `[north, east]` in metres per second.
- `fix_type`: GNSS fix-quality indicator.
- `num_sats`: number of satellites.
- `hdop`: optional horizontal dilution of precision.
- `vdop`: optional vertical dilution of precision.
- `valid`: boolean validity flag.
- `sequence`: optional source sequence number.
- `source_topic`: optional PX4 topic name.
- `source_instance`: optional PX4 instance number.

## Stream health

Each stream shall expose:

- `valid`.
- `stale`.
- `gap`.
- `out_of_order`.
- `invalid_value`.
- `dropped_count`.
- `last_timestamp_ns`.

## Frame conversion

IMU horizontal acceleration is expected in the body frame:

```text
[forward, right]
```

GNSS/local navigation quantities are expected in the 2D NED projection:

```text
[north, east]
```

The conversion requires yaw:

```text
north = cos(yaw) * forward - sin(yaw) * right
east  = sin(yaw) * forward + cos(yaw) * right
```

## Status

This is a Week 1 interface draft. Exact PX4 field mapping and
thresholds require review and measurement.
