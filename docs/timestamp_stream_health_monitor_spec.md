# Future Integrity Co-processor — Timestamp & Stream-Health Monitor

## 1. Purpose

This document specifies the first future hardware block for the navigation-integrity system.

The selected block is a deterministic **Timestamp & Stream-Health Monitor**. Its purpose is to detect timestamp ordering and stream-timing anomalies in PX4 sensor streams and report those conditions to software.

The current Week 4 implementation is software-only. The Python model is the behavioural golden reference for a future hardware implementation.

The intended evolution is:

```text
Python golden model
        ↓
C++/integration reference if required
        ↓
RTL
        ↓
RTL simulation
        ↓
FPGA/SoC prototype
```

This document defines the behaviour and hardware/software boundary. It does not commit the project to an FPGA, MCU, ASIC, or particular physical bus.

---

## 2. Selected Hardware Block

```text
Timestamp and Stream-Health Monitor
```

The block performs timing/integrity monitoring only.

### Current v0 implemented streams

```text
IMU  → sensor_combined.timestamp
GNSS → vehicle_gps_position.timestamp
```

### Planned extension point

```text
Attitude → vehicle_attitude.timestamp
```

The attitude stream is justified by an observed duplicate-timestamp issue during this sprint, but it is **not part of the current Week 4 automated replay or Golden Model verification**.

---

## 3. Owner

Person H — Hardware / Future-Chip Owner.

Final system-level interface, fault-policy, and architecture decisions remain coordinated with the software/estimator team.

---

## 4. Hardware Input Boundary

### 4.1 Internal PX4 input interface

The intended hardware input boundary is **uORB**, not MAVLink.

Reason:

- PX4 internal topic rates represent the actual internal sensor/data stream.
- MAVLink telemetry can be throttled below PX4 internal publication rates.
- Using MAVLink as the timing-monitor input would therefore measure telemetry behaviour rather than the internal stream's timing health.

MAVLink may be used later for reporting monitor status to a GCS, but it is not the intended timing-monitor input.

### 4.2 Input representation

The monitor should consume timestamps at the PX4/uORB boundary in their native **microsecond** representation.

The monitor is deliberately placed before downstream software timestamp transformations so it can independently observe the source timing.

This is an architectural boundary decision; direct physical uORB-to-hardware integration has not yet been implemented.

---

## 5. Scope

### 5.1 In scope

- IMU timestamp ordering.
- GNSS timestamp ordering.
- Duplicate detection.
- Out-of-order detection.
- IMU gap detection.
- GNSS gap detection.
- GNSS staleness detection.
- Fault/event counters.
- Health flags.
- Aggregate stream-health state.
- Reset behaviour.
- Runtime-configurable timing thresholds.
- `timestamp` as the primary timing signal.
- `timestamp_sample` as a secondary/future latency signal.

### 5.2 Out of scope

- PX4/ULog parsing.
- MAVLink parsing as a hardware input.
- GNSS latitude/longitude conversion.
- Body-to-NED conversion.
- Full EKF.
- Covariance update.
- NIS/CUSUM or other statistical GNSS/EKF integrity detection.
- Floating-point statistical health logic.
- Mission-level failsafe decisions.
- Actuator control.
- Sensor-data modification.
- FPGA deployment decision.
- MCU-vs-FPGA selection.
- Final physical bus selection.
- ASIC implementation.
- PCB design.

The hardware block remains a **stream-health observer**, not a safety controller or estimator.

---

## 6. Monitored PX4 Fields

### 6.1 Primary v0 fields

| Stream | PX4 topic | Primary field | Unit |
|---|---|---|---|
| IMU | `sensor_combined` | `timestamp` | µs |
| GNSS | `vehicle_gps_position` | `timestamp` | µs |

### 6.2 Future extension

| Stream | PX4 topic | Field | Status |
|---|---|---|---|
| Attitude | `vehicle_attitude` | `timestamp` | Future extension |

### 6.3 Secondary timestamp

Where available, `timestamp_sample` should also be carried as a secondary field.

The initial v0 timing policy is based on:

```text
timestamp
```

The monitor may expose or retain:

```text
timestamp - timestamp_sample
```

as a future processing-latency signal.

No separate latency threshold policy is frozen in Week 4.

---

## 7. Week 3 Measurement Evidence

The selected PX4/SITL dataset produced the following measured timing characteristics.

### IMU — `sensor_combined`

```text
Samples:           66,247
Median interval:   4,000 µs
Mean interval:     4,006.46 µs
Minimum interval:  4,000 µs
Maximum interval:  84,000 µs
Non-increasing:    0
Intervals > 2×:    18
Approx. rate:      249.6 Hz
```

### GNSS — `vehicle_gps_position`

```text
Samples:           8,041
Median interval:   32,000 µs
Mean interval:     33,008.46 µs
Minimum interval:  32,000 µs
Maximum interval:  100,000 µs
Non-increasing:    0
Intervals > 2×:    1
Approx. rate:      30.3 Hz
```

These are the empirical inputs used to derive the v0 timing thresholds.

---

## 8. Timing Thresholds

### 8.1 IMU gap threshold

Measured median:

```text
4,000 µs
```

v0 rule:

```text
IMU gap = interval > 2 × median
         = interval > 8,000 µs
```

Therefore:

```text
imu_gap_limit_us = 8000
```

### 8.2 GNSS gap threshold

Measured median:

```text
32,000 µs
```

v0 rule:

```text
GNSS gap = interval > 2 × median
          = interval > 64,000 µs
```

Therefore:

```text
gnss_gap_limit_us = 64000
```

### 8.3 GNSS stale threshold

Provisional v0 rule:

```text
GNSS stale = current_time - last_accepted_gnss_timestamp
             > 3 × measured median
```

Therefore:

```text
gnss_stale_limit_us = 96000
```

### 8.4 Threshold status

The values:

```text
8 ms IMU gap
64 ms GNSS gap
96 ms GNSS stale
```

are **evidence-backed v0 thresholds**, not universal PX4 requirements.

They were validated against one real PX4/SITL log. Before hard-freezing them as RTL requirements, the team should validate them against at least one additional independent real log.

Thresholds therefore remain **runtime-configurable** in the hardware concept.

---

## 9. Timestamp Processing Rules

For each stream:

```text
dt = current_timestamp - previous_accepted_timestamp
```

### 9.1 First valid sample

For the first valid sample:

- Accept the sample.
- Store its timestamp.
- Mark the stream initialized.
- Do not report a gap.
- Do not report duplicate or out-of-order behaviour.

### 9.2 Increasing timestamp

If:

```text
current_timestamp > previous_timestamp
```

then:

```text
dt = current_timestamp - previous_timestamp
```

The sample is accepted.

### 9.3 Duplicate timestamp

If:

```text
current_timestamp == previous_timestamp
```

then:

- Assert duplicate indication.
- Increment duplicate counter.
- Reject the duplicate sample by default.
- Do not replace the previous accepted timestamp.
- Enter `DEGRADED` unless already in `FAULT`.

### 9.4 Out-of-order timestamp

If:

```text
current_timestamp < previous_timestamp
```

then:

- Assert out-of-order indication.
- Increment out-of-order counter.
- Reject the sample.
- Do not replace the previous accepted timestamp.
- Enter `FAULT`.

---

## 10. Gap Detection

### 10.1 IMU

If:

```text
dt > 8000 µs
```

then:

```text
imu_gap = true
```

and:

- increment `imu_gap_count`
- enter `DEGRADED`

The valid, newer timestamp is still accepted.

### 10.2 GNSS

If:

```text
dt > 64000 µs
```

then:

```text
gnss_gap = true
```

and:

- increment `gnss_gap_count`
- enter `DEGRADED`

The valid, newer timestamp is still accepted.

A gap is therefore a **recoverable timing anomaly**, unlike an out-of-order timestamp.

---

## 11. GNSS Staleness

The monitor stores:

```text
last_accepted_gnss_timestamp
```

GNSS age is:

```text
gnss_age = current_time - last_accepted_gnss_timestamp
```

If:

```text
gnss_age > 96000 µs
```

then:

```text
gnss_stale = true
```

and:

- increment `gnss_stale_count`
- enter `DEGRADED`

No GNSS measurement is fabricated, interpolated, or substituted.

---

## 12. Recovery

After a recoverable event:

- A newer valid timestamp is accepted.
- Active gap/stale/duplicate indications may clear according to the current event state.
- Historical counters are retained.
- Stream history is not silently reset.

A healthy stream can return from `DEGRADED` to `NOMINAL`.

An out-of-order fault places the monitor in `FAULT` and requires explicit reset before returning to `INIT`.

---

## 13. Health State Machine

States:

```text
INIT
NOMINAL
DEGRADED
FAULT
```

### State meanings

| State | Meaning |
|---|---|
| `INIT` | Required streams have not yet been initialized |
| `NOMINAL` | Streams are ordered and within timing limits |
| `DEGRADED` | Recoverable gap, stale, or duplicate condition exists |
| `FAULT` | Out-of-order timestamp or equivalent unrecoverable integrity fault |

### Initial transitions

| Current state | Event | Next state |
|---|---|---|
| `INIT` | Required stream initialization | `NOMINAL` |
| `NOMINAL` | IMU/GNSS gap | `DEGRADED` |
| `NOMINAL` | GNSS stale | `DEGRADED` |
| `NOMINAL` | Duplicate | `DEGRADED` |
| `NOMINAL` | Out-of-order | `FAULT` |
| `DEGRADED` | Healthy recovery | `NOMINAL` |
| `DEGRADED` | Out-of-order | `FAULT` |
| `FAULT` | Explicit reset | `INIT` |

The final safety response remains software-owned.

---

## 14. Outputs

The hardware should provide all three forms of status:

### 14.1 Event flags

Real-time indications:

```text
imu_gap
gnss_gap
gnss_stale
duplicate
out_of_order
```

### 14.2 Aggregate state

```text
INIT
NOMINAL
DEGRADED
FAULT
```

### 14.3 Historical counters

At minimum:

```text
imu_gap_count
gnss_gap_count
gnss_stale_count
duplicate_count
out_of_order_count
```

Flags provide immediate information, the aggregate state provides a compact health summary, and counters provide historical/audit information.

---

## 15. Input Interface Concept

Conceptual hardware inputs:

```text
clk
reset
enable

imu_valid
imu_timestamp_us
imu_timestamp_sample_us

gnss_valid
gnss_timestamp_us
gnss_timestamp_sample_us

attitude_valid                  # future extension
attitude_timestamp_us           # future extension
attitude_timestamp_sample_us   # future extension

now_timestamp_us

imu_gap_limit_us
gnss_gap_limit_us
gnss_stale_limit_us

clear_faults
```

`attitude_*` signals are listed as an extension point only and are not part of the current v0 verified implementation.

The physical stream transport and exact bus remain TBD.

---

## 16. Output Interface Concept

Conceptual outputs:

```text
imu_gap
gnss_gap
gnss_stale
duplicate
out_of_order

imu_gap_count
gnss_gap_count
gnss_stale_count
duplicate_count
out_of_order_count

last_imu_timestamp_us
last_gnss_timestamp_us

integrity_stream_state
```

Optional/future:

```text
imu_timestamp_latency_us
gnss_timestamp_latency_us
```

derived from `timestamp - timestamp_sample`.

---

## 17. Register-Map Concept

The hardware/software control interface is conceptually memory-mapped.

This is a **register-map concept**, not a commitment to AXI, APB, SPI, Wishbone, or another physical bus.

| Address | Register | Access | Purpose |
|---:|---|---|---|
| `0x00` | `CONTROL` | RW | Enable, clear faults, reset stream state |
| `0x04` | `STATUS` | RO | State and active fault flags |
| `0x08` | `IMU_GAP_LIMIT_US` | RW | IMU gap threshold |
| `0x0C` | `GNSS_GAP_LIMIT_US` | RW | GNSS gap threshold |
| `0x10` | `GNSS_STALE_LIMIT_US` | RW | GNSS stale threshold |
| `0x14` | `IMU_GAP_COUNT` | RO | IMU gap counter |
| `0x18` | `GNSS_GAP_COUNT` | RO | GNSS gap counter |
| `0x1C` | `GNSS_STALE_COUNT` | RO | GNSS stale counter |
| `0x20` | `DUPLICATE_COUNT` | RO | Duplicate counter |
| `0x24` | `OUT_OF_ORDER_COUNT` | RO | Out-of-order counter |
| `0x28` | `IMU_LAST_TS` | RO | Last accepted IMU timestamp |
| `0x30` | `GNSS_LAST_TS` | RO | Last accepted GNSS timestamp |
| `0x38` | `IMU_TIMESTAMP_SAMPLE` | RO | Latest secondary sample timestamp |
| `0x40` | `GNSS_TIMESTAMP_SAMPLE` | RO | Latest secondary sample timestamp |

Exact register packing, bus protocol, and address width remain implementation-stage decisions.

---

## 18. Numerical Representation

The first hardware candidate requires no floating-point arithmetic.

| Quantity | Representation | Initial width | Unit |
|---|---|---:|---|
| Timestamp | Unsigned integer | 64 bits | µs |
| Time interval | Unsigned integer | 64 bits | µs |
| GNSS age | Unsigned integer | 64 bits | µs |
| Fault/event counters | Saturating unsigned integer | 32 bits | count |
| State | Enum | 2–3 bits | N/A |
| Flags | Boolean/bit fields | 1 bit each | N/A |

All counters are saturating and do not wrap to zero.

Counter width is therefore no longer a TBD for v0.

---

## 19. Buffering Requirement

The v0 algorithm requires only O(1) state.

No FIFO is required for the core timing-monitor algorithm.

Minimum persistent state includes:

```text
last accepted timestamp per monitored stream
initialization state per stream
active flags
health state
event counters
configuration thresholds
```

A historical trend buffer is outside v0 scope.

---

## 20. Fault Response Boundary

The hardware monitor reports integrity conditions only.

It does not:

- modify sensor measurements
- generate replacement measurements
- modify EKF state
- arm or disarm the vehicle
- command actuators
- trigger mission-level failsafes
- make final navigation decisions

The system-level response remains owned by PX4/software.

---

## 21. Coordinate Convention

The project-wide navigation convention is NED.

This block does not consume position, velocity, acceleration, or attitude vectors and therefore does not perform coordinate-frame conversion.

NED is recorded here only as a project-level convention; no NED arithmetic is required by the timing-monitor v0.

---

## 22. Software Golden Model

Reference implementation:

```text
src/integrity_observer/timestamp_health_monitor.py
```

The Python model is the current behavioural reference.

### Automated tests

Test file:

```text
tests/test_timestamp_health_monitor.py
```

Current result:

```text
13 passed
```

The tests cover:

1. First-sample initialization
2. Normal IMU stream
3. Normal GNSS stream
4. IMU gap
5. GNSS gap
6. GNSS stale
7. Duplicate IMU timestamp
8. Duplicate GNSS timestamp
9. Out-of-order IMU timestamp
10. Out-of-order GNSS timestamp
11. Recovery
12. Reset
13. Counter behaviour

---

## 23. Real PX4/SITL Validation

The real log replay used:

```text
sample_sensor_combined_0.csv
sample_vehicle_gps_position_0.csv
```

Input sizes:

```text
IMU  = 66,247 samples
GNSS = 8,041 samples
```

### Chronological replay result

```text
IMU gaps       = 18
GNSS gaps      = 1
GNSS stale     = 1
Duplicates     = 0
Out-of-order   = 0

Final state    = NOMINAL
```

The chronological replay processed IMU and GNSS events in timestamp order.

One GNSS stale event was observed around:

```text
381,712,000 µs
```

alongside a GNSS gap condition.

This demonstrates that the monitor can distinguish:

```text
GNSS GAP
```

from:

```text
GNSS STALE
```

while allowing the health state to recover to `NOMINAL`.

---

## 24. Week 4 Verification Status

### Completed

- [x] Hardware candidate selected
- [x] Scope frozen
- [x] uORB selected as intended input boundary
- [x] Primary IMU/GNSS fields identified
- [x] `timestamp` selected as primary timing signal
- [x] `timestamp_sample` reserved as secondary/future signal
- [x] IMU/GNSS timing thresholds derived from Week 3 measurements
- [x] Runtime-configurable thresholds specified
- [x] Gap detection specified
- [x] Duplicate detection specified
- [x] Out-of-order detection specified
- [x] GNSS stale detection specified
- [x] Health state machine specified
- [x] Flags, aggregate state, and counters specified
- [x] Reset behaviour specified
- [x] 32-bit counter width specified
- [x] No-FIFO/O(1) buffering requirement established
- [x] Conceptual memory-mapped register interface specified
- [x] Python Golden Model implemented
- [x] 13/13 automated tests passed
- [x] Real PX4/SITL timestamp replay completed
- [x] Chronological replay completed
- [x] Real-log timing events documented
- [x] Vehicle-attitude timestamp identified as a justified future extension

### Deliberately deferred

- [ ] Second independent real-log validation
- [ ] Final RTL requirement freeze
- [ ] MCU vs FPGA decision
- [ ] Physical bus/protocol selection
- [ ] Final register packing/addressing
- [ ] Hardware clock target
- [ ] Physical deployment platform
- [ ] RTL implementation

---

## 25. Final Hardware Boundary

The current hardware concept is intentionally limited to:

```text
          PX4 uORB
             │
      timestamp metadata
             │
             ▼
┌──────────────────────────────┐
│ Timestamp & Stream-Health    │
│          Monitor             │
│                              │
│ ordering                     │
│ gap detection                │
│ duplicate detection          │
│ out-of-order detection       │
│ GNSS stale detection         │
│ counters                     │
│ health state                 │
└───────────────┬──────────────┘
                │
                ▼
          PX4 software
                │
          optional MAVLink
                │
                ▼
               GCS
```

The monitor is therefore a small, deterministic integrity observer rather than a second estimator or safety controller.

## 26. Freeze Decision

**Week 4 behavioural/software scope is ready to freeze.**

The remaining pre-RTL evidence item is a second independent real log to increase confidence that the 2×/3× threshold multipliers generalize beyond the current SITL flight.

No broader hardware scope is justified by the current evidence.

---

**Integration note (Person D, 2026-08-25):** this is the second, decision-resolved iteration of this
spec (supersedes the earlier version merged from H's first two documents). As before, the referenced
implementation (`src/integrity_observer/timestamp_health_monitor.py`), test file
(`tests/test_timestamp_health_monitor.py`), and sample datasets are **not present in this repository or
any branch** — only this specification and `docs/timestamp_monitor_px4_mapping.md` were provided. See
`docs/week4_report_H.md` for the validation report and the same caveat.
