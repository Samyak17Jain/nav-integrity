# Embedded Deployment Constraints — Person H Week 4

## 1. Purpose

Define the current constraints for the future Timestamp + Stream Health Monitor based on the measured PX4/SITL evidence and the Week 4 behavioural verification.

The document intentionally does not prematurely select an MCU, FPGA, PCB, or physical bus.

The current hardware concept is a software-verified behavioural design. Direct physical uORB-to-hardware integration has not yet been implemented.

## 2. Candidate function

The selected hardware block is:

**Timestamp + Stream Health Monitor**

Primary responsibilities:

- maintain per-stream timing expectations
- capture source timestamps
- calculate inter-arrival Δt
- detect large gaps
- detect duplicate timestamps
- detect out-of-order timestamps
- detect stale GNSS
- maintain fault/anomaly counters
- expose compact health flags
- expose an aggregate health state

The block is a timing/stream-integrity observer. It does not implement a second navigation estimator, sensor fusion, actuator control, or mission-level failsafe decisions.

## 3. Input boundary and monitored streams

### 3.1 Logical input boundary

The intended internal PX4 input boundary is:

**PX4 uORB**

MAVLink is not the intended monitor input because its telemetry rate can be lower than PX4 internal publication rates. MAVLink may be used later for reporting monitor status to a GCS.

### 3.2 Primary v0 streams

| Stream | PX4 topic | Primary field | Native unit | Measured median interval | Approx. rate |
|---|---|---|---|---:|---:|
| IMU | `sensor_combined` | `timestamp` | µs | 4,000 µs | 249.6 Hz |
| GNSS | `vehicle_gps_position` | `timestamp` | µs | 32,000 µs | 30.3 Hz |

These values come from the Week 3 timestamp-derived measurements, not from nominal sample-count assumptions.

### 3.3 Extension stream

`vehicle_attitude.timestamp` is a justified future extension because a duplicate-timestamp issue was observed on that stream during this sprint.

It is not part of the current v0 automated replay or Golden Model verification.

## 4. Timing requirements and thresholds

The monitor requires per-stream configuration. A single timing threshold must not be applied to all streams.

### 4.1 IMU

Measured median interval:

```text
4,000 µs
```

v0 gap rule:

```text
IMU gap when Δt > 8,000 µs
```

Configuration:

```text
imu_gap_limit_us = 8000
```

Observed in the real replay:

```text
IMU gaps = 18
```

### 4.2 GNSS

Measured median interval:

```text
32,000 µs
```

v0 gap rule:

```text
GNSS gap when Δt > 64,000 µs
```

Configuration:

```text
gnss_gap_limit_us = 64000
```

Observed in the real replay:

```text
GNSS gaps = 1
```

### 4.3 GNSS stale

v0 stale rule:

```text
GNSS stale when
current_time - last_accepted_gnss_timestamp > 96,000 µs
```

Configuration:

```text
gnss_stale_limit_us = 96000
```

Observed in the chronological real-log replay:

```text
GNSS stale events = 1
```

### 4.4 Threshold status

The 8 ms / 64 ms / 96 ms values are evidence-backed v0 thresholds derived from one real PX4/SITL log.

They are runtime-configurable and should be validated against at least one additional independent real log before being treated as final RTL requirements.

## 5. Timestamp resolution

PX4 timestamps in the selected data are represented in microseconds.

The hardware monitor should therefore preserve source timestamp information at microsecond resolution or provide an explicitly equivalent resolution sufficient for the selected thresholds.

The monitor's primary timing arithmetic is performed in microseconds.

This is a timing-observability requirement, not a final clock/MCU selection.

## 6. Timestamp semantics

Where a source provides both:

- `timestamp`
- `timestamp_sample`

the implementation must preserve their distinction.

### Primary v0 signal

`timestamp` is the primary field for:

- ordering
- duplicate detection
- out-of-order detection
- inter-arrival Δt
- gap detection
- GNSS staleness

### Secondary signal

`timestamp_sample` is a secondary/future latency signal.

The difference:

```text
timestamp - timestamp_sample
```

may be exposed or retained for future latency analysis, but no separate latency threshold logic is frozen in v0.

The exact availability/placement of `timestamp_sample` for each selected PX4 topic must be confirmed from the recorded message/CSV field list before hardware implementation.

## 7. GNSS health

GNSS receiver health fields may include:

- fix type
- satellite count
- HDOP/VDOP
- EPH/EPV
- jamming state
- spoofing state
- velocity validity

These fields are outside the current v0 timing-monitor logic.

The monitor does not reimplement the GNSS receiver or statistical GNSS integrity logic.

If GNSS/EKF health is moved to hardware later, it should be treated as a separately justified hardware block.

## 8. Estimator integrity

The PX4 logs expose:

- innovations
- innovation variances
- innovation test ratios
- estimator status
- GNSS estimator checks
- GNSS estimator aid-source information

The current hardware block does not duplicate the EKF or the software NIS/CUSUM integrity detector.

The selected boundary remains:

```text
PX4 sensor/uORB timing
        ↓
Timestamp + Stream Health Monitor
        ↓
compact timing/integrity status
        ↓
PX4/software response logic
```

Hardware does not make final navigation or failsafe decisions.

## 9. Event counters

The v0 hardware counters are:

- `imu_gap_count`
- `gnss_gap_count`
- `gnss_stale_count`
- `duplicate_count`
- `out_of_order_count`

Counter width:

```text
32-bit unsigned
```

Counters are saturating and do not wrap in the v0 concept.

Other candidate counters such as GNSS spoof/jamming or estimator-fault counters are outside the current timing-only hardware block.

## 10. Interface constraints

The current decisions are:

| Item | Decision |
|---|---|
| Logical input transport | PX4 uORB boundary |
| Primary timestamp unit | µs |
| Primary timestamp | `timestamp` |
| Secondary timestamp | `timestamp_sample` as future latency signal |
| Streams in verified v0 | IMU + GNSS |
| Attitude stream | Future extension |
| Output format | flags + aggregate state + counters |
| Reset | Required and software-visible |
| Overflow behaviour | Saturating counters |
| Physical bus/protocol | TBD |
| MCU vs FPGA | TBD |
| Physical uORB-to-hardware mechanism | TBD |

The physical transport, companion-computer architecture, and target platform remain intentionally open.

## 11. Resource sizing

Do not claim a final CPU/FPGA requirement from the current log alone.

The highest measured nominal v0 stream rate is approximately 250 Hz.

The core v0 algorithm requires O(1) state and does not require a FIFO.

Minimum persistent state includes:

- previous accepted timestamp per monitored stream
- stream initialization state
- last accepted GNSS timestamp
- event flags
- aggregate state
- event counters
- configurable thresholds

No historical trend buffer is required by the core timing algorithm.

Final resource sizing must still account for:

- number of streams eventually monitored
- timestamp width
- timestamp processing
- health logic
- interface overhead
- worst-case event bursts
- future stream additions
- selected deployment platform

## 12. Integration constraint

The team currently has a fixed-Δt estimator path.

Person H should not independently change the estimator contract.

The future monitor provides timestamp-health information; it does not silently modify the estimator's data contract.

The integration decision remains with the shared software/estimator contract.

Potential future interface choices include:

1. timestamp only
2. measured Δt
3. both timestamp and Δt

For the current hardware concept, the monitor internally calculates Δt from timestamps and reports timing-health results.

## 13. Hardware boundary recommendation

Keep the hardware block at the level of:

**timestamp + stream health + compact integrity/status outputs**

rather than implementing a second navigation estimator.

Current v0 boundary:

```text
PX4 uORB
    ↓
Timestamp + Stream Health Monitor
    ↓
flags + health state + counters
    ↓
PX4 software
    ↓
optional MAVLink/GCS reporting
```

## 14. Verification status

Python Golden Model:

```text
src/integrity_observer/timestamp_health_monitor.py
```

Automated tests:

```text
tests/test_timestamp_health_monitor.py
```

Result:

```text
13 passed
```

Real chronological replay:

```text
IMU samples       = 66,247
GNSS samples      = 8,041

IMU gaps          = 18
GNSS gaps         = 1
GNSS stale        = 1
Duplicates        = 0
Out-of-order      = 0

Final state       = NOMINAL
```

This confirms the timing-monitor behaviour against the current PX4/SITL log.

## 15. Remaining deployment decisions

The following remain deliberately deferred:

- second independent real-log validation of thresholds
- exact `timestamp_sample` field availability/placement
- inclusion and verification of `vehicle_attitude.timestamp`
- MCU vs FPGA
- target hardware clock frequency
- physical bus/protocol
- exact physical uORB-to-hardware bridge
- final register packing/address map

These should be resolved only when the corresponding integration/platform evidence is available.

## 16. Scope freeze

The current hardware scope is:

**Timestamp + Stream Health Monitor only.**

Out of scope for this block:

- EKF implementation
- NIS/CUSUM GNSS/EKF integrity logic
- sensor-data modification
- actuator control
- mission-level failsafe
- PCB design
- ASIC implementation
- premature FPGA/MCU selection

The purpose of the hardware block is independent timing/integrity observation while keeping system-level response in software.

---

**Integration note (Person D, 2026-08-26):** this is the Week 4 update of the Week 3
version of this document (`27bccd5`). Content is consistent with, and largely restates
in constraints-oriented form, the decision-resolved `docs/timestamp_stream_health_monitor_spec.md`
(`f2d005f`) — same thresholds, same scope freeze, same deferred-platform reasoning. As with
that spec, the referenced implementation (`src/integrity_observer/timestamp_health_monitor.py`),
test file, and sample datasets are **not present in this repository or any branch** — this
remains a specification document, not independently verified code. See
`docs/hardware_decisions_h_week4.md` for the accompanying decision-confirmation request and
D's recommended responses.
