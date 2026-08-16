# Hardware/Software Partition v0

## 1. Document status

- Document: Hardware/Software Partition v0
- Owner: Person 1 / H — Hardware and Future-Chip Owner
- Status: Draft for team review
- Scope: Software-only requirements and future hardware architecture
- Physical hardware this month: Not planned
- FPGA deployment this month: Not planned
- RTL implementation this month: Optional and only after the software model is stable

This document defines the boundary between the current software
navigation-integrity observer and a future integrity co-processor.

The hardware candidate described here is not being deployed during the
current month. It is being specified from measured software and sensor
requirements.

---

## 2. Purpose

The purpose of this partition is to determine:

1. Which functions remain software-only.
2. Which functions are suitable for future deterministic hardware.
3. What data crosses the future hardware boundary.
4. What timing, throughput, storage, and precision requirements apply.
5. How the future hardware will be verified against a software reference.

The partition shall be based on measured software requirements rather
than on hardware implementation preference alone.

---

## 3. Ownership

### 3.1 Hardware and future-chip owner

Person 1 / H owns:

- Hardware/software partitioning.
- Selection of the future hardware candidate.
- Hardware candidate behavioural requirements.
- Input/output stream definition.
- Timing and throughput requirements.
- Numerical representation and precision requirements.
- Register and configuration interface concept.
- Future reset and fault behaviour.
- Python golden reference model.
- Future C++ reference and RTL equivalence strategy.
- Readiness decision for future FPGA work.

### 3.2 Integration owner

The integration owner supports:

- Existing software pipeline.
- `data_io.py`.
- PX4/ULog data extraction.
- Adapter integration.
- Test execution.
- Connecting the source-facing and pipeline-facing schemas.

### 3.3 Joint ownership

The following are joint tasks:

- Reconciling `interfaces.py` with `data_io.py`.
- Agreeing the canonical conversion boundary.
- Confirming the required fields for the observer.
- Verifying source-to-pipeline conversion.
- Reviewing the hardware candidate against real software behaviour.

The integration owner may implement support code, but the final hardware
boundary and future-chip architecture are owned by Person 1 / H.

---

## 4. Current system boundary

The current system is:

```text
PX4 sensor topics or ULog
        |
        v
PX4/source adapter
        |
        v
Source-facing sensor schema
ImuSample / GnssSample
        |
        v
Unit, timestamp, frame, and validity conversion
        |
        v
Pipeline-facing schema
ImuMeasurement / GnssMeasurement
        |
        v
Software navigation-integrity observer
        |
        v
Integrity state and diagnostics
```

A future hardware block shall not directly parse ULog files or
PX4-specific message structures.

The future hardware block shall receive a clean, explicitly defined,
timestamped stream.

---

## 5. Current implementation scope

The current observer is two-dimensional.

### Active navigation quantities

- North position.
- East position.
- North velocity.
- East velocity.
- Horizontal acceleration.
- Yaw.
- Yaw rate.
- Sensor timestamps.
- Stream-health flags.
- Integrity state.

### Out-of-scope quantities

- Down position.
- Altitude.
- Vertical velocity.
- Roll.
- Pitch.
- Vertical acceleration.
- Roll rate.
- Pitch rate.
- Full 3D attitude.
- Full EKF implementation in hardware.

### Coordinate conventions

The internal navigation convention is the horizontal projection of PX4
NED:

```text
+X: North
+Y: East
```

The horizontal body-frame convention is PX4 FRD projected into 2D:

```text
+x: Forward
+y: Right
```

All vector orderings shall be written explicitly. No unnamed vector such
as `data[0:2]` shall cross an interface without frame documentation.

---

## 6. Canonical data and timestamp conventions

### 6.1 Internal timestamp

The canonical internal timestamp is:

```text
timestamp_ns
```

It is:

- An unsigned integer.
- Expressed in nanoseconds.
- Monotonic time since system boot.
- Intended to represent measurement time.

### 6.2 PX4 timestamp conversion

PX4 source timestamps are commonly expressed in microseconds since
system start.

The conversion is:

```text
timestamp_ns = timestamp_us * 1000
```

The conversion shall happen exactly once.

The original source timestamp shall be retained as metadata where
possible:

```text
source_timestamp_us
timestamp_ns
```

### 6.3 Timestamp semantics

The following shall remain distinct:

```text
measurement timestamp
publication timestamp
logging timestamp
observer-processing timestamp
```

The observer shall use the measurement timestamp for sensor age,
sample intervals, residual timing, and gap detection unless another
choice is explicitly justified.

---

## 7. Candidate function inventory

The following functions are present or expected in the software observer:

| Function | Inputs | Outputs | State | Current owner | Hardware suitability |
|---|---|---|---|---|---|
| PX4/ULog parsing | File or PX4 message | Source fields | Low | Software | No |
| Unit conversion | Source values | Canonical values | Low | Software | Possible but unnecessary |
| Timestamp conversion | `timestamp_us` | `timestamp_ns` | Low | Software | Possible |
| Timestamp ordering | Current/previous timestamp | Health flag | Yes | Software | High |
| Gap detection | Consecutive timestamps | Gap duration/flag | Yes | Software | High |
| Duplicate detection | Current/previous timestamp | Duplicate flag | Yes | Software | High |
| Out-of-order detection | Current/previous timestamp | Fault flag | Yes | Software | High |
| Stream staleness | Current time/last sample time | Stale flag | Yes | Software | High |
| Validity checking | Sensor fields | Validity flags | Low | Software | Medium |
| Frame conversion | Vector/yaw | Navigation vector | Low | Software | Medium |
| GNSS WGS84 conversion | Latitude/longitude/reference | North/East position | Yes | Software | Low |
| Residual calculation | Predicted/measured values | Residual | Maybe | Software | Medium |
| Threshold comparison | Residual/threshold | Alarm flag | Low | Software | High |
| Integrity state machine | Flags/residuals | Integrity state | Yes | Software | High |
| Diagnostics/logging | States/counters | Logs | Yes | Software | No |
| Configuration management | Parameters | Active settings | Yes | Software | No |

---

## 8. Hardware/software classification

### 8.1 Software-only functions

The following remain software-only for the current project phase:

#### PX4 and ULog processing

- ULog file decoding.
- uORB message decoding.
- PX4 topic selection.
- Instance selection.
- Message-version handling.
- Source-field mapping.

#### Sensor semantic conversion

- WGS84 latitude/longitude conversion.
- Local North/East origin selection.
- Body-to-navigation frame conversion when it requires attitude.
- Sensor calibration policy.
- Specific-force interpretation.
- GNSS quality interpretation.

#### System-level behaviour

- Experiment configuration.
- Parameter loading.
- Logging.
- Telemetry.
- Fault reporting to the operator.
- Software update and configuration management.
- Recovery policy.
- High-level navigation-estimator integration.

#### Algorithmic functions not yet frozen

- Full EKF or UKF.
- Full sensor fusion.
- Adaptive thresholds.
- Spoofing classification.
- Multi-sensor arbitration.
- Complex residual generation.

These functions may later be reconsidered, but they shall not be
moved to hardware before their software behaviour and numerical
requirements are stable.

---

### 8.2 Hardware candidates

The following functions are candidates for a future co-processor:

#### Candidate A — Timestamp and stream-health monitor

- Timestamp comparison.
- Timestamp subtraction.
- Gap detection.
- Duplicate detection.
- Out-of-order detection.
- Staleness detection.
- Fault counters.
- Stream-health state.

#### Candidate B — FIFO and deterministic sample buffer

- Timestamped sample storage.
- Bounded buffering.
- Stream alignment.
- Backpressure.
- Drop counting.

#### Candidate C — Residual calculator

- Fixed-size vector subtraction.
- Squared-error calculation.
- Norm or weighted norm.
- Residual validity.

#### Candidate D — Threshold and integrity state machine

- Threshold comparison.
- Hysteresis.
- Debounce counts.
- State transitions.
- Fault latching and clearing.

---

## 9. Selected first hardware candidate

### 9.1 Decision

The selected first candidate is:

```text
Timestamp and Stream-Health Monitor
```

### 9.2 Owner

```text
Person 1 / H
```

### 9.3 Reason for selection

This candidate is selected because it:

- Is small and self-contained.
- Uses deterministic integer operations.
- Is independent of a full navigation estimator.
- Directly detects data-integrity problems.
- Can operate at the sensor stream rate.
- Has clear input and output behaviour.
- Can be represented as a finite-state machine.
- Can be verified with exact Python test vectors.
- Has minimal dependence on floating-point arithmetic.
- Is useful even if later residual algorithms change.

### 9.4 Candidate status

```text
Current month:
Software reference and behavioural specification.

Next phase:
C++ reference implementation and interface review.

Later phase:
RTL implementation and simulation.

Future phase:
FPGA prototype if requirements remain stable.
```

This status represents a development sequence. It does not change
hardware ownership.

---

## 10. Candidate hardware boundary

### 10.1 Inputs to the future block

The future block shall receive already-decoded and validated stream
records.

#### Common input signals

```text
clk
reset
enable
configuration_write
configuration_data
```

#### IMU stream

```text
imu_valid
imu_timestamp_ns
imu_sequence
imu_input_error
```

The future block does not need the complete IMU vector for the initial
timestamp-monitor candidate. The vector may remain in software.

#### GNSS stream

```text
gnss_valid
gnss_timestamp_ns
gnss_sequence
gnss_input_error
```

#### Observer-time input

```text
now_timestamp_ns
```

This is required to determine GNSS age and staleness.

### 10.2 Outputs from the future block

```text
imu_accepted
gnss_accepted
imu_gap
gnss_gap
imu_duplicate
gnss_duplicate
imu_out_of_order
gnss_out_of_order
imu_stale
gnss_stale
invalid_timestamp
clock_reset_detected
stream_health_state
imu_fault_count
gnss_fault_count
last_imu_timestamp_ns
last_gnss_timestamp_ns
last_imu_dt_ns
last_gnss_dt_ns
gnss_age_ns
```

The exact output list shall be frozen only after the Python reference
model and observer requirements are reviewed.

---

## 11. Candidate block behaviour

### 11.1 Reset

After reset:

- All accepted-sample state is cleared.
- Last timestamps are invalid.
- Fault counters are zero.
- Health flags are cleared.
- The first valid sample initializes the stream.
- The first sample does not produce a gap solely because no previous
  sample exists.

### 11.2 First sample

For the first valid IMU or GNSS sample:

- Accept the sample.
- Store its timestamp.
- Mark the stream initialized.
- Do not calculate a gap.
- Do not calculate a period from an undefined previous timestamp.

### 11.3 Normal sample

If:

```text
current_timestamp_ns > previous_timestamp_ns
```

and:

```text
dt_ns <= maximum_allowed_interval_ns
```

then:

- Accept the sample.
- Update the previous timestamp.
- Clear the active gap flag if recovery is permitted.
- Report the time difference.

### 11.4 Duplicate timestamp

If:

```text
current_timestamp_ns == previous_timestamp_ns
```

then the sample is a duplicate or simultaneous sample.

Initial proposed behaviour:

- Accept only if duplicate policy is enabled.
- Otherwise flag duplicate.
- Do not report a positive sample interval.
- Increment the duplicate counter if implemented.

### 11.5 Out-of-order timestamp

If:

```text
current_timestamp_ns < previous_timestamp_ns
```

then:

- Reject the sample.
- Set the out-of-order flag.
- Increment the out-of-order counter.
- Do not replace the last accepted timestamp.

### 11.6 Gap

If:

```text
dt_ns > maximum_allowed_interval_ns
```

then:

- Accept or reject according to the configured policy.
- Set the gap flag.
- Report the measured gap.
- Increment the gap counter.
- Do not fabricate missing samples.

Initial proposed policy:

```text
Accept the current sample but flag the gap.
```

This allows the software observer to decide whether the stream can
continue.

### 11.7 GNSS staleness

If:

```text
now_timestamp_ns - last_gnss_timestamp_ns
    > maximum_gnss_age_ns
```

then:

```text
gnss_stale = true
```

The block shall not create a new GNSS measurement.

### 11.8 Clock reset

If a new timestamp is substantially earlier than the last accepted
timestamp, the block shall report a clock reset or stream restart.

The exact reset threshold must be defined during verification.

---

## 12. Functions intentionally excluded from the first block

The initial timestamp and stream-health block shall not perform:

- ULog parsing.
- PX4 topic decoding.
- WGS84 conversion.
- Latitude/longitude-to-North/East conversion.
- Body-to-NED rotation.
- Full IMU integration.
- GNSS/IMU fusion.
- EKF propagation.
- EKF update.
- Spoofing classification.
- Floating-point residual calculation.
- Operator logging.
- Mission-level failsafe decisions.

These remain software responsibilities.

---

## 13. Timing and throughput requirements

Final requirements shall be derived from PX4 SITL and available logs.

### 13.1 Required measurements

Measure:

- IMU source rate.
- GNSS source rate.
- Maximum source rate.
- Maximum burst rate.
- Timestamp jitter.
- Largest observed gap.
- Out-of-order count.
- Duplicate count.
- Maximum GNSS age.
- Observer deadline.
- Input-to-output latency.

### 13.2 Initial performance targets

The following are provisional targets, not measured results:

```text
Throughput:
At least the maximum measured IMU input rate.

Input handling:
One timestamped sample per accepted stream transaction.

Processing latency:
Bounded and deterministic.

Timestamp width:
64 bits.

Timestamp unit:
Nanoseconds internally.

Counter behaviour:
Saturating counters.

Output:
Health flags available within the observer deadline.
```

### 13.3 Rate distinction

The following rates shall be reported separately:

```text
sensor physical sampling rate
PX4 publication rate
PX4 logging rate
adapter processing rate
observer consumption rate
future hardware input rate
```

A ULog configured to log a topic at a limited interval does not prove
that the physical sensor itself runs at that lower rate.

---

## 14. Data-rate calculation

For a stream:

```text
payload_rate_bytes_per_second =
    samples_per_second × payload_bytes_per_sample
```

For all streams:

```text
total_rate =
    payload_rate
    + timestamp_metadata_rate
    + health_metadata_rate
    + protocol_overhead
```

The report shall include:

- Stream name.
- Source topic.
- Instance.
- Measured sample count.
- Start timestamp.
- End timestamp.
- Mean period.
- Maximum period.
- Gap count.
- Payload size.
- Estimated bytes per second.

---

## 15. Latency budget

The complete latency chain is:

```text
physical measurement
  + PX4 publication
  + transport/logging
  + source decoding
  + schema conversion
  + buffering
  + candidate-block processing
  + observer processing
  + result publication
```

The future hardware candidate only owns its own processing portion.

It shall not be credited with eliminating latency caused by:

- ULog parsing.
- Operating-system scheduling.
- PX4 publication.
- GNSS measurement age.
- Software configuration.
- Logging.

Report at least:

- Mean latency.
- 95th-percentile latency.
- 99th-percentile latency.
- Maximum latency.
- Candidate-block processing latency.
- End-to-end observer latency.

---

## 16. Numerical representation

### 16.1 Timestamp

Use unsigned integer timestamps.

Proposed width:

```text
64 bits
```

Proposed unit:

```text
nanoseconds
```

### 16.2 Time differences

Use integer subtraction for:

```text
dt_ns
gnss_age_ns
gap_duration_ns
```

Floating-point seconds may be created in software for algorithmic use,
but the timestamp monitor should use integer quantities.

### 16.3 Counters

Fault counters shall be saturating.

For a counter of width `N`:

```text
counter_next = min(counter_current + 1, 2^N - 1)
```

The initial counter width is provisional and shall be selected after
estimating the required mission duration and fault rate.

### 16.4 Configuration thresholds

Thresholds shall be represented in the same unit as the measured
quantity where practical:

```text
imu_gap_limit_ns
gnss_stale_limit_ns
```

No implicit conversion shall occur inside the hardware block.

---

## 17. Software reference model

Before RTL, Person 1/H shall maintain a deterministic Python reference
model.

The model shall implement:

- Reset.
- Stream initialization.
- Timestamp acceptance.
- Duplicate detection.
- Out-of-order detection.
- Gap detection.
- GNSS staleness.
- Fault counters.
- Health-state output.

The reference model shall be independent of the RTL implementation.

The reference model is the behavioural golden model for future C++ and
RTL verification.

---

## 18. Verification strategy

### 18.1 Unit tests

Test:

- Reset.
- First IMU sample.
- First GNSS sample.
- Normal increasing timestamps.
- Equal timestamps.
- Backward timestamps.
- Large gaps.
- GNSS staleness.
- Clock reset.
- Counter saturation.
- Recovery after a gap.
- Simultaneous IMU and GNSS input.

### 18.2 Boundary tests

Test:

- Timestamp zero.
- Maximum representable timestamp.
- Minimum non-zero interval.
- Maximum allowed interval.
- One unit above maximum interval.
- Counter maximum.
- Configuration threshold change.
- Reset during an active fault.

### 18.3 Golden-vector format

Each vector shall contain:

```text
vector name
initial configuration
input sequence
expected output sequence
expected counters
expected final state
```

### 18.4 Equivalence sequence

The future implementation sequence is:

```text
Python reference
      ↓
C++ reference
      ↓
RTL model
      ↓
RTL simulation
      ↓
FPGA prototype
```

Each later model shall be compared against the previous reference.

---

## 19. Schema reconciliation boundary

The source-facing and pipeline-facing schemas are separate by design.

### Source-facing schema

```text
ImuSample
GnssSample
```

Purpose:

- Preserve PX4/source semantics.
- Preserve source timestamps.
- Preserve source metadata.
- Preserve source quality fields.
- Preserve original vector dimensionality where practical.

### Pipeline-facing schema

```text
ImuMeasurement
GnssMeasurement
```

Purpose:

- Supply the fields required by the current observer.
- Use canonical internal units.
- Use canonical frame and ordering.
- Represent current 2D requirements.

### Conversion

Conversion shall happen exactly once in a dedicated module:

```text
src/integrity_observer/conversions.py
```

The future hardware candidate shall receive the canonical, validated
stream after conversion.

---

## 20. Configuration interface concept

The future block shall expose configurable limits for at least:

```text
enable
clear_faults
imu_gap_limit_ns
gnss_gap_limit_ns
gnss_stale_limit_ns
duplicate_policy
gap_accept_policy
```

Configuration requirements:

- Configuration values shall have defined reset defaults.
- Configuration writes shall be atomic from the block's perspective.
- Invalid values shall be rejected or clamped according to policy.
- Configuration changes shall be observable in diagnostics.
- Configuration changes shall not silently corrupt stream state.

---

## 21. Register/interface concept

This is a conceptual map only. It is not yet tied to APB, AXI-Lite,
Wishbone, SPI, or another bus.

| Address | Name | Access | Description |
|---:|---|---|---|
| `0x00` | `CONTROL` | RW | Enable, clear faults, reset stream state |
| `0x04` | `STATUS` | RO | Current health state and active flags |
| `0x08` | `IMU_GAP_LIMIT_LO` | RW | Lower 32 bits of IMU gap threshold |
| `0x0C` | `IMU_GAP_LIMIT_HI` | RW | Upper 32 bits of IMU gap threshold |
| `0x10` | `GNSS_GAP_LIMIT_LO` | RW | Lower 32 bits of GNSS gap threshold |
| `0x14` | `GNSS_GAP_LIMIT_HI` | RW | Upper 32 bits of GNSS gap threshold |
| `0x18` | `GNSS_STALE_LIMIT_LO` | RW | Lower 32 bits of stale threshold |
| `0x1C` | `GNSS_STALE_LIMIT_HI` | RW | Upper 32 bits of stale threshold |
| `0x20` | `IMU_LAST_TS_LO` | RO | Lower 32 bits of last IMU timestamp |
| `0x24` | `IMU_LAST_TS_HI` | RO | Upper 32 bits of last IMU timestamp |
| `0x28` | `GNSS_LAST_TS_LO` | RO | Lower 32 bits of last GNSS timestamp |
| `0x2C` | `GNSS_LAST_TS_HI` | RO | Upper 32 bits of last GNSS timestamp |
| `0x30` | `IMU_FAULT_COUNT` | RO | Saturating IMU fault counter |
| `0x34` | `GNSS_FAULT_COUNT` | RO | Saturating GNSS fault counter |
| `0x38` | `IMU_DT_LO` | RO | Lower 32 bits of latest IMU interval |
| `0x3C` | `IMU_DT_HI` | RO | Upper 32 bits of latest IMU interval |
| `0x40` | `GNSS_AGE_LO` | RO | Lower 32 bits of GNSS age |
| `0x44` | `GNSS_AGE_HI` | RO | Upper 32 bits of GNSS age |

The final register map shall be created only after the behavioural
model and software configuration requirements are stable.

---

## 22. Streaming interface concept

A future streaming interface may contain:

```text
stream_valid
stream_ready
stream_type
stream_timestamp_ns
stream_sequence
stream_source_error
stream_payload
```

For the initial timestamp-monitor candidate, the payload may contain
only the metadata required for health checking.

A stream transaction shall be accepted only when:

```text
stream_valid && stream_ready
```

Backpressure, dropped transactions, and overflow shall be observable.

The interface shall define:

- Whether IMU and GNSS share one stream.
- Whether they use separate streams.
- Whether timestamps are sampled on acceptance.
- Whether source sequence numbers are required.
- What happens when the block is not ready.

---

## 23. Fault and safe-state behaviour

The block shall fail visibly rather than silently.

Required principles:

- Invalid timestamps shall not be accepted as normal.
- Out-of-order samples shall not overwrite accepted state.
- Counter overflow shall saturate rather than wrap.
- Reset shall return the block to a known state.
- Configuration errors shall be reported.
- Stream overflow shall be reported.
- A stalled block shall be detectable by software.
- Health flags shall remain valid during fault conditions.

The block shall report faults to software. It shall not independently
command vehicle actuators or make mission-level flight decisions.

---

## 24. Current hardware/software boundary

### Software owns

```text
PX4 decoding
ULog decoding
source-topic selection
unit conversion
frame conversion
GNSS geodetic conversion
sensor calibration
quality interpretation
configuration loading
logging
high-level observer
mission-level response
```

### Future hardware owns

```text
timestamp comparison
timestamp subtraction
gap detection
duplicate detection
out-of-order detection
staleness comparison
fault counting
stream-health state
low-latency status generation
```

### Joint interface responsibility

```text
validated input stream definition
timestamp semantics
threshold units
reset behaviour
fault flag meanings
verification vectors
```

---

## 25. Exit criteria for this partition

This partition is ready for the next phase when:

- [ ] The observer operation inventory is complete.
- [ ] The selected hardware candidate is frozen for review.
- [ ] Input and output semantics are documented.
- [ ] Timestamp units and meaning are confirmed.
- [ ] Frame conventions are confirmed.
- [ ] `interfaces.py` and `data_io.py` reconciliation is planned.
- [ ] Data-rate measurements are available or explicitly marked TBD.
- [ ] Latency requirements are available or explicitly marked TBD.
- [ ] A Python reference model exists.
- [ ] Golden test vectors exist.
- [ ] No function is assigned to hardware without a measurable reason.
- [ ] No software-only function is accidentally assumed to be hardware.
- [ ] Person 1/H approves the candidate boundary.

---

## 26. Open questions

The following must be resolved before RTL:

1. What exact PX4 topics feed the observer?
2. What exact timestamp field represents measurement time?
3. Are timestamps converted before or after the source-facing schema?
4. What is the maximum measured IMU rate?
5. What is the maximum measured GNSS rate?
6. What is the maximum observed burst rate?
7. What is the required observer deadline?
8. What are the exact gap and stale thresholds?
9. Does the hardware block receive IMU/GNSS payloads or only metadata?
10. Are IMU and GNSS separate streams?
11. What bus or streaming protocol will be used?
12. What counter widths are required?
13. What clock frequency is assumed for the future target?
14. What reset and watchdog mechanism is required?
15. What is the exact C++/RTL equivalence tolerance, if any arithmetic is
    added later?

---

## 27. Decision summary

Person 1/H owns the hardware and future-chip architecture.

The current month is a software-only requirements and reference-model
phase. No physical hardware is required for the ownership decision.

The selected first future hardware candidate is:

```text
Timestamp and Stream-Health Monitor
```

The selected candidate will be specified, modelled, and verified before
any future C++ or RTL implementation.

The first future implementation path is:

```text
Python golden model
→ C++ reference
→ RTL
→ RTL simulation
→ FPGA prototype
```
