# Sensor Dropout and Data-Loss Behaviour

## 1. Purpose

This document defines how the navigation-integrity observer handles:

- Missing sensor samples.
- Large timestamp gaps.
- Stale measurements.
- Invalid values.
- Duplicate timestamps.
- Out-of-order samples.
- Sensor restarts.
- Recovery after a data-loss event.

The system shall expose data-loss conditions explicitly. It shall not
silently fabricate, reorder, or reuse sensor data as if it were valid.

---

## 2. Scope

The current implementation is two-dimensional.

Active sensor information includes:

- Horizontal IMU data.
- Yaw rate.
- GNSS latitude and longitude.
- Local North/East position where available.
- North/East velocity where available.
- Timestamp and stream-health information.

Vertical motion, altitude, roll, pitch, and full 3D estimation are out
of scope for the current implementation.

---

## 3. General principles

The system shall follow these principles:

1. A missing sample shall not be silently treated as a normal sample.
2. A rejected sample shall not update the last accepted timestamp.
3. A stale GNSS sample shall not be presented as a new measurement.
4. Invalid numeric values shall not enter the observer as valid data.
5. Out-of-order samples shall not overwrite accepted stream state.
6. Every data-loss event shall be observable through flags or counters.
7. Recovery shall be explicit and shall not erase fault history.
8. Sensor data shall not be interpolated by default.
9. Unit and frame conversions shall not be hidden inside error handling.
10. Thresholds shall be configurable and documented.

---

## 4. Stream health state

Each sensor stream shall expose the following information:

```text
valid
initialized
stale
gap
out_of_order
duplicate
invalid_value
invalid_timestamp
clock_reset
dropped_count
gap_count
last_accepted_timestamp_ns
last_received_timestamp_ns
```

The IMU and GNSS streams shall maintain separate health state.

Example:

```text
imu_gap = true
gnss_stale = false
imu_dropped_count = 2
gnss_dropped_count = 0
```

---

## 5. Definitions

### 5.1 Missing sample

A sample is missing when the expected next sample does not arrive.

It may be detected using:

- A timestamp interval larger than the allowed interval.
- A sequence-number discontinuity.
- An explicit source error.
- A known sensor or topic restart.

### 5.2 Gap

A gap is a period between two accepted samples that exceeds the
configured maximum interval.

```text
dt_ns = current_timestamp_ns - previous_timestamp_ns

gap = dt_ns > maximum_allowed_interval_ns
```

### 5.3 Dropout

A dropout is one or more consecutive missing samples.

A dropout may be:

- Single-sample dropout.
- Short burst dropout.
- Long-duration outage.

### 5.4 Stale data

A measurement is stale when its age exceeds the configured age limit.

```text
age_ns = now_timestamp_ns - last_accepted_timestamp_ns
```

For GNSS:

```text
gnss_stale = age_ns > maximum_gnss_age_ns
```

### 5.5 Invalid data

A sample is invalid when it contains:

- NaN.
- Positive infinity.
- Negative infinity.
- Missing required fields.
- Impossible coordinates.
- Unsupported fix status.
- Values outside configured physical limits.
- Invalid timestamp.

### 5.6 Out-of-order data

A sample is out of order when:

```text
current_timestamp_ns < last_accepted_timestamp_ns
```

### 5.7 Duplicate data

A sample is duplicate or simultaneous when:

```text
current_timestamp_ns == last_accepted_timestamp_ns
```

The final duplicate policy shall be confirmed with the observer owner.

---

## 6. Default policy table

| Condition | Accept sample? | Update last timestamp? | Health result | Counter |
|---|---|---|---|---|
| Normal sample | Yes | Yes | Valid | None |
| One missing IMU sample | No sample exists | Next valid sample updates it | IMU gap | Gap count |
| One missing GNSS sample | No sample exists | Next valid sample updates it | GNSS age increases | Gap count |
| Large timestamp gap | Configurable | Usually yes for current valid sample | Gap flag | Gap count |
| GNSS beyond age limit | No new sample | No | GNSS stale | Stale event |
| NaN or infinity | No | No | Invalid value | Invalid count |
| Invalid coordinate | No | No | Invalid GNSS | Invalid count |
| Backward timestamp | No | No | Out of order | Out-of-order count |
| Duplicate timestamp | Configurable | Configurable | Duplicate | Duplicate count |
| Clock reset | No until reinitialized | No | Clock reset | Reset count |
| Valid sample after fault | Yes if checks pass | Yes | Recovery | No counter reset |

---

## 7. IMU dropout behaviour

### 7.1 Single missed IMU sample

When one IMU sample is missing:

1. Detect the increased timestamp interval.
2. Calculate the gap duration.
3. Set `imu_gap = true`.
4. Increment `imu_gap_count`.
5. Do not create a fabricated IMU sample.
6. Pass the next valid IMU sample only if it passes all checks.
7. Inform the observer that propagation timing was degraded.

The observer owner shall decide whether a single missed IMU sample is
recoverable.

### 7.2 Multiple missed IMU samples

For multiple consecutive missing IMU samples:

1. Keep `imu_gap = true`.
2. Report the total gap duration.
3. Increment the dropout counter according to the selected counting
   policy.
4. Do not integrate over missing samples as if measurements existed.
5. Apply the observer's degraded or fault state.
6. Recover only after a valid, correctly timestamped sample arrives.

### 7.3 IMU outage

During an extended IMU outage:

```text
imu_valid = false
imu_gap = true
imu_stale = true
```

The exact point at which `imu_stale` becomes true shall be configured
separately from the single-gap threshold.

---

## 8. GNSS dropout behaviour

### 8.1 Single missed GNSS sample

When one GNSS sample is missing:

1. Do not create a fabricated GNSS position.
2. Retain the last valid GNSS sample only if required by the observer.
3. Increase its age continuously.
4. Report the current GNSS age.
5. Mark the stream stale after the configured age threshold.

A held GNSS value must never be labelled as a new measurement.

### 8.2 Extended GNSS outage

During an extended outage:

```text
gnss_valid = false
gnss_stale = true
```

The observer may continue inertial propagation if that is supported,
but the absence of GNSS shall remain visible to the integrity logic.

### 8.3 GNSS recovery

A GNSS stream recovers when a new sample:

- Has a valid timestamp.
- Has a timestamp later than the last accepted timestamp.
- Has valid coordinates.
- Meets the minimum quality policy.

On recovery:

- Clear the active stale flag.
- Preserve the accumulated fault counters.
- Report the recovery event if required.
- Do not reset the entire observer state automatically.

---

## 9. Invalid numeric values

A sample shall be rejected if any required value is:

```text
NaN
+Infinity
-Infinity
```

For IMU data, check:

- Horizontal acceleration.
- Yaw rate.
- Timestamp.
- Optional full-vector fields if preserved.

For GNSS data, check:

- Latitude.
- Longitude.
- Local North/East position.
- North/East velocity.
- HDOP.
- VDOP.
- Timestamp.

An invalid sample shall not:

- Update the last accepted timestamp.
- Update the estimator state.
- Clear an existing fault.
- Be counted as a valid measurement.

---

## 10. Range checks

### 10.1 IMU checks

The IMU sample shall be rejected or quarantined if:

- Acceleration is outside configured physical limits.
- Yaw rate is outside configured physical limits.
- The vector has the wrong number of elements.
- The timestamp is invalid.
- The source reports clipping or saturation and policy says to reject it.

The initial physical limits are:

```text
Maximum horizontal acceleration: TBD
Maximum yaw rate: TBD
```

These values shall be reviewed using vehicle dynamics and measured
sensor data.

### 10.2 GNSS checks

The GNSS sample shall be rejected or marked unusable if:

```text
latitude < -90 degrees
latitude > +90 degrees
longitude < -180 degrees
longitude > +180 degrees
```

Also check:

- Negative satellite count.
- Invalid fix type.
- Non-positive HDOP when present.
- Non-positive VDOP when present.
- Impossible velocity.
- Non-finite values.
- Invalid timestamp.

A GNSS sample with poor quality may be preserved for diagnostics but
must not necessarily be used for a navigation update.

---

## 11. Timestamp errors

### 11.1 Backward timestamp

If:

```text
current_timestamp_ns < last_accepted_timestamp_ns
```

then:

- Reject the sample.
- Do not update the last accepted timestamp.
- Set `out_of_order = true`.
- Increment `out_of_order_count`.
- Preserve the received timestamp for diagnostics.

### 11.2 Duplicate timestamp

If:

```text
current_timestamp_ns == last_accepted_timestamp_ns
```

then the default policy is:

- Set `duplicate = true`.
- Increment `duplicate_count`.
- Do not calculate a positive time interval.
- Accept or reject the sample according to the final stream policy.

The duplicate policy must be identical in the Python reference model and
any future hardware implementation.

### 11.3 Invalid timestamp

Reject a sample if its timestamp is:

- Missing.
- Negative.
- Non-integer.
- Not representable.
- From an invalid clock domain.
- Otherwise inconsistent with the timestamp contract.

### 11.4 Clock reset

A clock reset is suspected when:

- The timestamp moves backward by a large amount.
- The timestamp unexpectedly returns near zero.
- The source reports a restart.
- The timestamp sequence changes discontinuously.

Default behaviour:

1. Stop accepting samples as normal.
2. Set `clock_reset = true`.
3. Preserve the last pre-reset timestamp for diagnostics.
4. Reinitialize the stream only after an explicit reset or restart policy.
5. Do not silently connect pre-reset and post-reset time.

---

## 12. Sequence-number errors

If sequence numbers are available:

```text
expected_sequence = previous_sequence + 1
```

A discontinuity shall set:

```text
sequence_gap = true
```

A sequence gap shall be reported even when timestamps appear valid.

If sequence numbers are unavailable, timestamp-based gap detection remains
mandatory.

---

## 13. Data holding and interpolation policy

### 13.1 Default policy

The system shall not interpolate missing sensor samples by default.

### 13.2 GNSS hold-last-value

A last-value hold may be used temporarily for software display or
prediction, but it shall include:

```text
gnss_held = true
gnss_age_ns
gnss_stale
```

The held value shall not be treated as a new GNSS measurement.

### 13.3 IMU interpolation

IMU interpolation is disabled by default because it can hide timing
faults and alter inertial propagation.

If interpolation is introduced later, it shall be:

- Explicitly enabled.
- Bounded by a maximum gap.
- Marked in the sample metadata.
- Tested against the non-interpolated reference.

---

## 14. Recovery behaviour

A stream may recover after a fault when a new sample:

- Passes numerical validation.
- Has a valid timestamp.
- Has a timestamp later than the last accepted timestamp.
- Meets the source-quality requirements.

On recovery:

- Clear only the active fault flag that has recovered.
- Preserve historical counters.
- Record the recovery timestamp.
- Do not erase the event from diagnostics.
- Do not reset unrelated stream health.

Example:

```text
Before recovery:
imu_gap = true
imu_gap_count = 3

After valid recovery:
imu_gap = false
imu_gap_count = 3
```

---

## 15. Observer-visible interface

The observer shall receive the following stream-health information:

### IMU

```text
imu_valid
imu_gap
imu_stale
imu_out_of_order
imu_duplicate
imu_invalid_value
imu_invalid_timestamp
imu_clock_reset
imu_dropped_count
imu_gap_count
imu_last_accepted_timestamp_ns
imu_last_received_timestamp_ns
imu_dt_ns
```

### GNSS

```text
gnss_valid
gnss_gap
gnss_stale
gnss_out_of_order
gnss_duplicate
gnss_invalid_value
gnss_invalid_timestamp
gnss_clock_reset
gnss_dropped_count
gnss_gap_count
gnss_last_accepted_timestamp_ns
gnss_last_received_timestamp_ns
gnss_age_ns
```

The final field names shall be reconciled with `interfaces.py` and
`data_io.py` before the PX4 adapter is implemented.

---

## 16. Counters

The implementation should maintain separate counters for:

```text
imu_gap_count
gnss_gap_count
imu_dropped_count
gnss_dropped_count
imu_invalid_count
gnss_invalid_count
imu_out_of_order_count
gnss_out_of_order_count
imu_duplicate_count
gnss_duplicate_count
imu_clock_reset_count
gnss_clock_reset_count
```

Counters shall:

- Start at zero after reset.
- Increment deterministically.
- Be observable by software.
- Saturate rather than wrap around.
- Not clear automatically during recovery.

---

## 17. Initial thresholds

The following are placeholders until measured from PX4 SITL or flight
logs:

```text
maximum_imu_interval_ns = TBD
maximum_gnss_interval_ns = TBD
maximum_gnss_age_ns = TBD
maximum_out_of_order_tolerance_ns = 0
maximum_recoverable_imu_gap_ns = TBD
maximum_recoverable_gnss_gap_ns = TBD
```

Thresholds shall be recorded as:

- Measured.
- Derived.
- Assumed.
- Configuration value.
- TBD.

A nominal sensor rate shall not be used as a final fault threshold
without allowing for scheduling jitter and real timing variation.

---

## 18. Verification scenarios

The following tests are required:

### Normal operation

- Regular IMU timestamps.
- Regular GNSS timestamps.
- Normal sensor values.
- No health faults.

### IMU data loss

- One missing IMU sample.
- Two consecutive missing IMU samples.
- Long IMU outage.
- Recovery after outage.

### GNSS data loss

- One missing GNSS sample.
- Multiple missing GNSS samples.
- GNSS stale threshold crossing.
- Recovery after GNSS returns.

### Timestamp faults

- Duplicate timestamp.
- Backward timestamp.
- Timestamp reset to zero.
- Large timestamp gap.
- Invalid timestamp type.
- Timestamp overflow.

### Value faults

- NaN acceleration.
- Infinite yaw rate.
- Invalid latitude.
- Invalid longitude.
- Invalid velocity.
- Invalid fix type.
- Invalid satellite count.

### Sequence faults

- One missing sequence number.
- Multiple missing sequence numbers.
- Sequence reset.

Each test shall verify:

- Accepted/rejected sample decision.
- Last accepted timestamp.
- Health flags.
- Fault counters.
- Recovery behaviour.
- Observer-visible result.

---

## 19. Ownership

Person 1 / H owns:

- The data-loss requirements.
- The hardware-visible fault signals.
- The fault-counter requirements.
- The future timestamp and stream-health block behaviour.

The integration owner owns:

- Connecting the policy to the existing pipeline.
- Mapping the flags into `data_io.py`.
- Running integration tests.

The observer owner owns:

- Deciding how each health flag affects estimator operation.
- Defining degraded and fault states.
- Defining whether held GNSS is allowed for a specific computation.

Final policy changes require review by all relevant owners.

---

## 20. Open questions

- What is the maximum recoverable IMU gap?
- What is the maximum acceptable GNSS age?
- Should duplicate samples be accepted or rejected?
- Should a gap accept the next valid sample or require stream reset?
- Which GNSS quality levels are usable?
- Does the estimator continue during an IMU gap?
- Does the estimator continue inertial propagation during GNSS loss?
- Which flags are warnings and which are hard faults?
- Are source sequence numbers available?
- What exact field names will be used after schema reconciliation?

---

## 21. Status

Status: Draft for review.

This document defines the intended behaviour but does not yet freeze
threshold values. Thresholds shall be updated after PX4 SITL timing
measurements.
