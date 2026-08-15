# Timestamp Contract

## 1. Purpose

This document defines the timestamp semantics and validation rules for
IMU and GNSS data entering the navigation-integrity observer.

The purpose is to ensure that all sensor samples have an unambiguous
measurement time and that timing faults are detected instead of being
silently ignored.

## 2. Internal timestamp representation

The internal interface shall use:

- Type: unsigned 64-bit integer.
- Unit: nanoseconds.
- Time base: monotonic time since system boot.
- Meaning: time at which the sensor measurement was taken.

The internal timestamp shall be named:

```text
timestamp_ns
```

The timestamp shall not represent:

- Wall-clock UTC time.
- File-write time.
- The time at which a log was saved.
- The time at which the observer processed the sample.

## 3. PX4 timestamp conversion

PX4 uORB and ULog timestamps are commonly represented as microseconds
since system start.

The conversion to the internal unit is:

```text
timestamp_ns = timestamp_us * 1000
```

The original PX4 timestamp shall be preserved in adapter metadata for
debugging and traceability.

The conversion changes the storage unit but does not create additional
physical timing accuracy. A microsecond-resolution source remains a
microsecond-resolution source even when stored as nanoseconds.

## 4. Measurement timestamp and publication timestamp

The measurement timestamp identifies when the sensor measurement was
taken.

A publication timestamp identifies when a message was published or made
available to another software component.

These timestamps shall not be treated as interchangeable.

If both timestamps are available, the adapter shall preserve both using
separate fields:

```text
timestamp_ns
timestamp_publication_ns
```

The observer shall use the measurement timestamp for time differences,
residual calculations, and sensor-age calculations unless a different
choice is explicitly documented.

## 5. Timestamp ordering

For each individual sensor stream:

- Timestamps shall not move backward.
- Samples with backward timestamps shall be rejected.
- Out-of-order samples shall increment an error counter.
- Equal timestamps shall be accepted only if the source and observer
  explicitly permit them.
- The first valid sample establishes the initial stream timestamp.

The timestamp ordering rule applies independently to the IMU and GNSS
streams.

## 6. Time difference

For two accepted samples:

```text
dt_ns = current_timestamp_ns - previous_timestamp_ns
```

For software calculations:

```text
dt_s = dt_ns / 1_000_000_000
```

The implementation shall calculate time differences using integer
timestamps before converting to floating-point seconds.

## 7. Gap detection

A timing gap shall be reported when the time difference between
consecutive samples exceeds the configured maximum interval.

```text
if dt_ns > maximum_allowed_interval_ns:
    gap = true
```

A gap shall not be silently filled by creating a fabricated sensor sample.

The system may optionally hold the last valid GNSS value for a limited
period, but the held value must be marked as stale.

## 8. Missing samples

Missing samples shall be detected through one or more of the following:

- Timestamp interval larger than the expected interval.
- Sequence-number discontinuity, if sequence numbers are available.
- Explicit source health information.
- End of a stream without a new sample.

Missing samples shall produce a diagnostic event or stream-health flag.

## 9. Out-of-order samples

If:

```text
current_timestamp_ns < previous_timestamp_ns
```

the sample shall be considered out of order.

The default behaviour is:

- Reject the sample.
- Do not update the last accepted timestamp.
- Increment the out-of-order counter.
- Set the out-of-order health flag.
- Record the source timestamp for debugging.

Reordering samples is not permitted unless it is implemented as an
explicit, bounded buffering policy.

## 10. Invalid timestamps

A sample shall be rejected or marked invalid if its timestamp is:

- Missing.
- Negative.
- Non-integer.
- Not representable in the selected integer type.
- Earlier than the last accepted timestamp.
- Associated with an invalid clock reset.
- Outside the configured operational time range.

## 11. Clock reset

A sudden decrease in timestamp indicates a possible:

- Sensor restart.
- PX4 restart.
- Log concatenation error.
- Clock-domain change.
- Timestamp conversion error.

The default behaviour is to reject samples until the stream is
reinitialized or an explicit reset event is received.

A clock reset shall not be silently interpreted as a normal sample gap.

## 12. Stream health fields

Each stream should expose the following health information:

```text
valid
stale
gap
out_of_order
invalid_timestamp
invalid_value
dropped_count
last_accepted_timestamp_ns
last_received_timestamp_ns
```

## 13. Initial proposed limits

The following limits are placeholders and must be measured from PX4
SITL logs before becoming final requirements:

```text
IMU nominal rate: to be measured
GNSS nominal rate: to be measured
Maximum IMU interval: to be determined
Maximum GNSS age: to be determined
Allowed timestamp jitter: to be determined
```

## 14. Verification requirements

Tests shall verify:

- Microsecond-to-nanosecond conversion.
- Correct timestamp ordering.
- Rejection of backward timestamps.
- Detection of large gaps.
- Handling of equal timestamps.
- Handling of missing timestamps.
- Handling of clock resets.
- Preservation of the original source timestamp.

## 15. Open questions

- Are equal timestamps valid for IMU samples?
- Are equal timestamps valid for GNSS samples?
- Which PX4 timestamp field is the correct measurement timestamp for
  each selected topic?
- What is the maximum acceptable IMU gap?
- What is the maximum acceptable GNSS age?
- Should timestamp faults be warning-level or fault-level events?
