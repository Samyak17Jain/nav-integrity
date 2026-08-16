# High-Rate Deterministic Operations

## 1. Purpose

This document identifies operations in the navigation-integrity observer
that:

- Run frequently.
- Have bounded execution time.
- Have predictable inputs and outputs.
- Can be implemented with fixed hardware resources.
- May benefit from low latency or deterministic timing.

This document supports the hardware/software partition for the future
integrity co-processor.

The current project remains software-only. No RTL or FPGA deployment is
required at this stage.

---

## 2. Definitions

### High-rate operation

An operation is high-rate when it executes once per sensor sample or
many times per observer cycle.

Examples:

- IMU timestamp processing.
- GNSS timestamp processing.
- FIFO enqueue/dequeue.
- Innovation or residual calculation.
- Threshold comparison.
- Fault-state updates.

### Deterministic operation

An operation is deterministic when:

- Its execution time is bounded.
- Its control flow is predictable.
- Its memory usage is bounded.
- The result does not depend on dynamic allocation or unbounded loops.
- The same input sequence produces the same output sequence.

### Hardware suitability

An operation is a good hardware candidate when it has:

- Stable requirements.
- Fixed-size inputs and outputs.
- Regular arithmetic.
- Frequent execution.
- Low-latency requirements.
- A clear software reference model.
- Simple verification requirements.

---

## 3. Current system context

The current data flow is:

```text
PX4 sensor topic or ULog
        |
        v
PX4/source adapter
        |
        v
Validated internal samples
        |
        v
Estimator or observer
        |
        v
Residual/innovation and health signals
        |
        v
Thresholding and integrity state
```

The future hardware boundary shall receive validated, canonical data.
It shall not parse ULog files or contain PX4-specific message-decoding
logic.

---

## 4. Candidate operation summary

| Operation | Typical trigger | Inputs | Outputs | State | Deterministic | Initial hardware suitability |
|---|---|---|---|---|---|---|
| Timestamp normalization | Every source sample | PX4 timestamp | Internal timestamp | No | Yes | Medium |
| Timestamp ordering | Every sample | Current/previous timestamp | Accept/reject flag | Yes | Yes | High |
| Timestamp subtraction | Every sample | Current/previous timestamp | `dt` | Yes | Yes | High |
| Gap detection | Every sample | `dt`, threshold | Gap flag | Yes | Yes | High |
| FIFO enqueue/dequeue | Every sample | Record, ready/valid | Stored record | Yes | Yes | Medium/High |
| Innovation calculation | Estimator update | Predicted/measured value | Innovation | Maybe | Yes if fixed | Medium |
| Innovation variance use | Estimator update | Innovation, variance | Test statistic | Maybe | Yes if fixed | Medium |
| Threshold comparison | Every residual/update | Residual, limit | Alarm/test flag | No | Yes | High |
| Hysteresis/debounce | Fault event | Alarm flag, counters | Stable alarm | Yes | Yes | High |
| Integrity state machine | Fault/update event | Health/test flags | Integrity state | Yes | Yes | High |
| Logging | Event or periodic | States/counters | Log records | Yes | Not always | Low |
| GNSS geodetic conversion | GNSS update | Lat/lon/reference | North/East position | Yes | Bounded but complex | Low initially |
| Full EKF update | Estimator update | State/covariance | New state | Yes | Mathematically bounded | Low initially |

---

## 5. Operation 1 — Timestamp normalization

### Function

Convert source timestamps into the internal timestamp convention.

Proposed conversion:

```text
timestamp_ns = timestamp_us * 1000
```

### Inputs

```text
timestamp_us
```

### Outputs

```text
timestamp_ns
```

### Execution characteristics

- One integer multiplication.
- One source sample at a time.
- No persistent state required.
- Fixed execution path.

### Hardware assessment

This operation is deterministic, but it should initially remain in
software because it belongs to the PX4/source adapter boundary.

Reason:

- It is part of source-specific conversion.
- Different sources may use different units.
- It is safer to give the future hardware a canonical timestamp.
- The operation is unlikely to be the performance bottleneck.

### Initial partition

```text
Current owner: Software
Future hardware: Not selected
```

---

## 6. Operation 2 — Timestamp ordering

### Function

Determine whether a new timestamp is:

- Greater than the previous timestamp.
- Equal to the previous timestamp.
- Less than the previous timestamp.

### Inputs

```text
current_timestamp_ns
previous_timestamp_ns
```

### Outputs

```text
timestamp_valid
duplicate
out_of_order
```

### Execution characteristics

- One or more integer comparisons.
- One register holding the last accepted timestamp.
- Fixed execution path.
- No floating-point arithmetic.

### Hardware assessment

This is highly suitable for hardware.

### Initial partition

```text
Current owner: Software reference
Future hardware: Selected candidate
```

---

## 7. Operation 3 — Timestamp subtraction

### Function

Calculate the interval between two accepted samples.

```text
dt_ns = current_timestamp_ns - previous_timestamp_ns
```

### Inputs

```text
current_timestamp_ns
previous_timestamp_ns
```

### Outputs

```text
dt_ns
```

### Execution characteristics

- One integer subtraction.
- Fixed 64-bit width proposed.
- No floating-point arithmetic.
- One operation per accepted sample.

### Hardware assessment

Highly suitable for hardware as part of the timestamp monitor.

### Initial partition

```text
Current owner: Software reference
Future hardware: Selected candidate
```

---

## 8. Operation 4 — Gap detection

### Function

Determine whether the time between samples exceeds the allowed interval.

```text
gap = dt_ns > maximum_allowed_interval_ns
```

### Inputs

```text
dt_ns
maximum_allowed_interval_ns
```

### Outputs

```text
gap_flag
gap_duration_ns
gap_count
```

### Execution characteristics

- One integer comparison.
- One optional subtract operation.
- Saturating counter.
- Fixed execution path.

### Hardware assessment

Highly suitable for hardware.

### Initial partition

```text
Current owner: Software reference
Future hardware: Selected candidate
```

---

## 9. Operation 5 — FIFO buffering

### Function

Temporarily store timestamped records when the producer and consumer
operate at different rates.

### Inputs

```text
stream_valid
stream_ready
sample_record
timestamp_ns
stream_type
```

### Outputs

```text
stream_ready
sample_record_out
fifo_empty
fifo_full
overflow
dropped_count
```

### Execution characteristics

- Fixed memory.
- Read/write pointers.
- Full/empty comparisons.
- Bounded storage.
- Potentially one enqueue and one dequeue per clock.

### Hardware assessment

FIFO buffering is a strong hardware candidate when measurements show:

- Burst traffic.
- Consumer scheduling variation.
- Multiple input streams.
- Required low-latency buffering.
- A known maximum queue depth.

However, FIFO depth must not be selected before data-rate and burst
measurements are available.

### Initial partition

```text
Current owner: Software buffer
Future hardware: Candidate, pending measured queue requirements
```

### Required measurements

- Maximum burst length.
- Maximum producer rate.
- Maximum consumer pause.
- Maximum tolerated queue depth.
- Sample record width.
- Overflow policy.

---

## 10. Operation 6 — Innovation or residual calculation

### Function

Compare a predicted value with a measurement.

Basic residual:

```text
innovation = measurement - prediction
```

For the current 2D project, possible examples include:

```text
position innovation:
innovation_pos_ne = measured_position_ne - predicted_position_ne

velocity innovation:
innovation_vel_ne = measured_velocity_ne - predicted_velocity_ne
```

The exact estimator output must be confirmed with Person N.

PX4's `EstimatorInnovations` message includes timestamp fields and
innovation-related values such as horizontal GPS position and velocity
innovation. These timestamps and innovation meanings must be confirmed
against the specific PX4 version being used. [25][135]

### Inputs

Possible inputs:

```text
measured_position_ne
predicted_position_ne
measured_velocity_ne
predicted_velocity_ne
innovation_variance
```

### Outputs

```text
innovation
innovation_variance
test_ratio
innovation_valid
```

### Execution characteristics

For a fixed 2D vector:

- Two subtractions for position.
- Two subtractions for velocity.
- Optional squaring.
- Optional division or reciprocal multiplication.
- Possible fixed-point or floating-point arithmetic.

### Hardware assessment

Potentially suitable, but not yet selected as the first hardware block.

Risks:

- Estimator interface may change.
- Numeric precision is not yet frozen.
- Units and scaling must be finalized.
- Variance and test-ratio calculations may require division.
- Full EKF internals are explicitly out of scope.

### Initial partition

```text
Current owner: Software
Future hardware: Secondary candidate
```

---

## 11. Operation 7 — Innovation test statistic

### Function

Convert an innovation into a normalized test quantity.

A simplified scalar form may be:

```text
test_ratio = innovation^2 / innovation_variance
```

The exact formula depends on the estimator and must not be invented
without Person N's confirmation.

### Inputs

```text
innovation
innovation_variance
test_limit
```

### Outputs

```text
test_ratio
test_pass
```

### Execution characteristics

- Squaring.
- Division or reciprocal multiplication.
- Comparison.
- Possible saturation for invalid variance.

### Hardware assessment

Potentially useful but numerically more complicated than timestamp
monitoring.

Before hardware selection, specify:

- Fixed-point format.
- Variance minimum.
- Division behaviour.
- Overflow behaviour.
- Invalid variance behaviour.
- Precision tolerance.
- Required throughput.

### Initial partition

```text
Current owner: Software
Future hardware: Candidate, not selected
```

---

## 12. Operation 8 — Threshold comparison

### Function

Compare a residual, test ratio, age, or fault count with a configured
limit.

Examples:

```text
residual > residual_limit
test_ratio > test_limit
gnss_age_ns > gnss_stale_limit_ns
fault_count > fault_limit
```

### Inputs

```text
measurement_value
configured_threshold
```

### Outputs

```text
threshold_exceeded
```

### Execution characteristics

- One comparison.
- Fixed execution path.
- No dynamic memory.
- Simple configuration dependency.

### Hardware assessment

Highly suitable for hardware after the quantity and scaling are frozen.

### Initial partition

```text
Current owner: Software
Future hardware: Candidate
```

---

## 13. Operation 9 — Hysteresis and debounce

### Function

Prevent a single noisy threshold crossing from rapidly toggling the
integrity state.

Example policy:

```text
Raise alarm after N consecutive failures.
Clear alarm after M consecutive passes.
```

### Inputs

```text
threshold_exceeded
raise_count_limit
clear_count_limit
```

### Outputs

```text
alarm_asserted
alarm_cleared
failure_count
pass_count
```

### Execution characteristics

- Small counters.
- Comparisons.
- Deterministic state.
- Fixed execution time.

### Hardware assessment

Suitable for hardware if the policy is frozen.

### Initial partition

```text
Current owner: Software
Future hardware: Candidate
```

---

## 14. Operation 10 — Integrity state machine

### Function

Convert health and test results into a stable integrity state.

Proposed states:

```text
INIT
NOMINAL
DEGRADED
FAULT
RECOVERING
```

### Example transitions

```text
INIT -> NOMINAL
when valid streams are initialized

NOMINAL -> DEGRADED
when a recoverable gap or stale condition occurs

DEGRADED -> NOMINAL
when valid data recovers

DEGRADED -> FAULT
when the fault persists beyond the configured limit

FAULT -> RECOVERING
when valid data returns

RECOVERING -> NOMINAL
after the recovery policy is satisfied
```

### Inputs

```text
imu_valid
gnss_valid
imu_gap
gnss_stale
out_of_order
test_ratio_exceeded
recovery_counter
```

### Outputs

```text
integrity_state
fault_latched
warning
recovery_status
```

### Execution characteristics

- Finite-state machine.
- Small counters.
- Deterministic transitions.
- Fixed state storage.
- No dynamic memory.

### Hardware assessment

Highly suitable in principle, but the state transitions must be frozen
by the observer owner before implementation.

### Initial partition

```text
Current owner: Software
Future hardware: Secondary candidate
```

---

## 15. Operation 11 — GNSS geodetic conversion

### Function

Convert latitude/longitude into local North/East metres.

### Inputs

```text
latitude
longitude
reference_latitude
reference_longitude
```

### Outputs

```text
north_m
east_m
```

### Execution characteristics

- Floating-point or fixed-point arithmetic.
- Reference-origin state.
- Potential trigonometric operations.
- More complex numerical verification.

### Hardware assessment

Not selected for initial hardware.

Reason:

- It is not the first integrity bottleneck.
- It depends on reference-origin policy.
- It is more numerically complex.
- It is naturally handled at the software adapter boundary.

### Initial partition

```text
Current owner: Software-only
Future hardware: Not selected
```

---

## 16. Operation 12 — Full EKF or estimator update

### Function

Update the navigation state using sensor measurements.

### Possible operations

- State propagation.
- Covariance propagation.
- Measurement prediction.
- Innovation generation.
- Kalman gain calculation.
- State correction.
- Covariance update.

### Hardware assessment

Full EKF in RTL is explicitly out of scope for the current month.

The estimator remains software-owned until:

- Its equations are stable.
- Its numerical format is defined.
- Its timing is measured.
- Its verification strategy is defined.
- Its resource and power costs justify hardware.

### Initial partition

```text
Current owner: Software-only
Future hardware: Out of scope for this phase
```

---

## 17. Operation priority

### Priority 1 — Selected first hardware block

```text
Timestamp ordering
Timestamp subtraction
Gap detection
Duplicate detection
Out-of-order detection
Staleness detection
Fault counters
```

These operations form the proposed timestamp and stream-health monitor.

### Priority 2 — Secondary candidates

```text
FIFO buffering
Threshold comparison
Hysteresis/debounce
Integrity state machine
```

These may be added to the future co-processor after requirements are
stable.

### Priority 3 — Research candidates

```text
Innovation calculation
Innovation test ratio
Residual norm
```

These require estimator-interface and numerical-precision review.

### Priority 4 — Software-only for now

```text
PX4/ULog parsing
GNSS geodetic conversion
Full EKF
Logging
Mission-level response
```

---

## 18. Proposed hardware/software partition

| Operation | Current implementation | Future hardware status | Reason |
|---|---|---|---|
| PX4/ULog parsing | Software | Software-only | Source-format dependent |
| Timestamp unit conversion | Software | Not selected | Adapter responsibility |
| Timestamp ordering | Software | Selected | Simple integer comparison |
| Timestamp subtraction | Software | Selected | Simple fixed-width arithmetic |
| Gap detection | Software | Selected | Deterministic threshold comparison |
| Duplicate detection | Software | Selected | Equality comparison |
| Out-of-order detection | Software | Selected | Less-than comparison |
| GNSS staleness | Software | Selected candidate | Timestamp-age comparison |
| Fault counters | Software | Selected | Small deterministic state |
| FIFO | Software | Candidate | Depends on burst measurements |
| Frame conversion | Software | Software-only initially | Depends on yaw and frame semantics |
| GNSS geodetic conversion | Software | Software-only initially | Nonlinear and configuration dependent |
| Innovation calculation | Software | Candidate | Numeric format not frozen |
| Innovation test ratio | Software | Candidate | Division/precision requirements |
| Thresholding | Software | Candidate | Suitable after scaling is frozen |
| Hysteresis/debounce | Software | Candidate | Suitable after policy is frozen |
| Integrity state machine | Software | Candidate | Suitable after transitions are frozen |
| Full EKF | Software | Out of scope | Too broad for current phase |
| Logging | Software | Software-only | System-level function |
| Mission response | Software | Software-only | High-level safety decision |

---

## 19. Measurement requirements

Before freezing hardware throughput, measure:

### Timestamping and stream health

- IMU sample rate.
- GNSS sample rate.
- Maximum sample rate.
- Minimum sample interval.
- Maximum sample interval.
- Timestamp jitter.
- Number of duplicate timestamps.
- Number of out-of-order timestamps.
- Largest gap.
- Maximum GNSS age.

### FIFO

- Maximum burst length.
- Maximum queue occupancy.
- Producer/consumer rate difference.
- Overflow count.
- Required buffering duration.

### Innovation calculation

- Innovation update rate.
- Vector dimensions.
- Number of arithmetic operations.
- Range of innovation values.
- Range of innovation variance.
- Required precision.
- Maximum allowable calculation latency.

### Threshold and state machine

- Threshold update rate.
- Fault-event rate.
- Required debounce duration.
- Required recovery duration.
- Number of states.
- Maximum state-transition latency.

---

## 20. Hardware selection criteria

A candidate may move from software to the selected hardware scope only
when:

- Its input and output semantics are stable.
- Its units and frames are documented.
- Its execution rate is measured.
- Its maximum latency is known.
- Its numerical representation is defined.
- Its reset behaviour is defined.
- Its fault behaviour is defined.
- A Python golden model exists.
- Test vectors exist.
- The hardware benefit is measurable.

---

## 21. Current conclusion

The first future hardware block is:

```text
Timestamp and Stream-Health Monitor
```

It includes:

- Timestamp ordering.
- Timestamp subtraction.
- Gap detection.
- Duplicate detection.
- Out-of-order detection.
- GNSS age/staleness detection.
- Fault counters.
- Stream-health state.

FIFO, innovation calculation, thresholding, hysteresis, and the integrity
state machine remain secondary candidates.

The full EKF, PX4 parser, GNSS geodetic conversion, and logging remain
software-owned.

This conclusion is a hardware-architecture decision owned by Person H.
The current month produces a software reference and requirements model;
it does not transfer hardware ownership or require physical hardware.
