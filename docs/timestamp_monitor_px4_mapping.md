# PX4 Topic Mapping — Timestamp & Stream-Health Monitor

## 1. Purpose

This document defines the PX4-to-monitor mapping for the Week 4 Timestamp & Stream-Health Monitor.

The mapping is intentionally limited to the fields required by the hardware candidate. It records the source topic, source field, internal monitor field, units, frame relevance, timestamp semantics, conversion, and validity behaviour.

The monitor is intended to observe PX4 internal timing at the **uORB boundary** rather than MAVLink telemetry.

---

## 2. Interface Decision

### Hardware input boundary

```text
PX4 uORB → Timestamp & Stream-Health Monitor
```

### Not used as hardware input

```text
MAVLink
```

MAVLink may be used later to report monitor status to a GCS, but it is not the timing-monitor input because telemetry rates can be lower than PX4's internal topic rates.

---

## 3. Naming Convention

Internal monitor names use `snake_case` and a unit suffix where the unit is part of the field meaning.

Examples:

```text
imu_timestamp_us
gnss_timestamp_us
imu_gap_limit_us
gnss_gap_limit_us
gnss_stale_limit_us
```

The monitor uses microseconds internally for its primary timing calculations.

This is deliberately different from the broader software pipeline where PX4 timestamps may be converted from microseconds to internal nanoseconds. The hardware monitor receives the source timestamp before that downstream conversion so that it can independently verify the source timing.

---

## 4. Primary v0 Mapping

| PX4 topic | PX4 field | Monitor field | Source unit | Monitor unit | Frame | Role | Status |
|---|---|---|---|---|---|---|---|
| `sensor_combined` | `timestamp` | `imu_timestamp_us` | µs | µs | N/A | Primary IMU publication timestamp | Implemented/validated |
| `vehicle_gps_position` | `timestamp` | `gnss_timestamp_us` | µs | µs | N/A | Primary GNSS publication timestamp | Implemented/validated |

### Why these two streams?

Week 3 timestamp measurements were performed directly on:

```text
sample_sensor_combined_0.csv
sample_vehicle_gps_position_0.csv
```

Measured results:

```text
sensor_combined:
median dt = 4,000 µs
rate ≈ 249.6 Hz

vehicle_gps_position:
median dt = 32,000 µs
rate ≈ 30.3 Hz
```

These streams therefore provide the measured basis for the v0 timing thresholds.

---

## 5. Secondary Timestamp Mapping

Where the PX4 message contains `timestamp_sample`, it is mapped as a secondary timestamp:

| PX4 field | Monitor field | Role | v0 behaviour |
|---|---|---|---|
| `timestamp_sample` | `imu_timestamp_sample_us` / `gnss_timestamp_sample_us` | Source/sample-time reference | Retain/expose; no latency threshold logic |

The secondary quantity is:

```text
timestamp - timestamp_sample
```

This represents a processing/publication latency signal.

The Week 4 hardware block does **not** define a separate latency fault threshold.

The exact presence and field placement of `timestamp_sample` in each selected PX4 CSV/topic must be confirmed from the project's recorded `selected_columns.txt` / topic schema before implementation.

---

## 6. Attitude Extension Mapping

A duplicate-timestamp problem was observed during this sprint on the attitude stream, making it a justified future extension.

| PX4 topic | PX4 field | Future monitor field | Source unit | Role | Status |
|---|---|---|---|---|---|
| `vehicle_attitude` | `timestamp` | `attitude_timestamp_us` | µs | Timestamp-ordering / timing monitor | Future extension |

This stream is **not part of the current Week 4 Golden Model replay or the 13 automated tests**.

It must be added as a separate verification extension rather than being silently treated as already validated.

If available, its `timestamp_sample` can similarly be retained as a future latency signal.

---

## 7. Raw vs Processed Input Decision

### Selected

```text
PX4 uORB native timestamp
        ↓
Timestamp & Stream-Health Monitor
```

The monitor receives the timestamp in PX4's native microsecond representation.

### Not selected for the hardware input

```text
PX4 uORB
   ↓
software conversion µs → ns
   ↓
processed timestamp
   ↓
hardware monitor
```

Reason:

The monitor's purpose is to independently observe source timing. Feeding it a timestamp after a software conversion would make the monitor dependent on the correctness of that conversion.

The monitor therefore performs its primary timing comparisons directly in microseconds.

---

## 8. Timestamp Semantics

### Primary timestamp

For the v0 hardware block:

```text
timestamp
```

is the primary timing signal.

It is used for:

- timestamp ordering
- duplicate detection
- out-of-order detection
- interval (`dt`) calculation
- gap detection
- GNSS stale detection

### Secondary sample timestamp

```text
timestamp_sample
```

is a secondary signal for future latency analysis.

No v0 fault decision is based on it.

---

## 9. Measurement vs Publication Timestamp

The v0 monitor intentionally distinguishes the two concepts:

```text
timestamp_sample
    ↓
measurement/sample timing

timestamp
    ↓
published/consumer-visible timing
```

For the current stream-health policy, `timestamp` is the primary signal because the monitor is checking the timing observed by the consuming system.

The difference:

```text
timestamp - timestamp_sample
```

is retained as a future diagnostic/latency metric.

The exact PX4 semantics for individual topics should be confirmed against the recorded message definitions before any latency-specific requirement is frozen.

---

## 10. Unit Conversion

### Hardware-monitor path

```text
PX4 source: µs
Monitor:    µs

Conversion: none
```

This is intentional.

### Broader software path

The existing project convention records:

```text
PX4 source: µs
general internal software representation: ns
```

The original Week 3 mapping notes explicitly identified the µs → ns conversion for the broader software pipeline.

The Week 4 hardware monitor is an exception in the sense that it performs its timing checks at the raw uORB boundary in µs.

No silent double conversion is permitted.

---

## 11. Frame Convention

The project-wide navigation convention is:

```text
Navigation frame: NED
2D ordering: [north, east]
```

However, this timing-monitor mapping has no position, velocity, acceleration, or attitude-vector inputs.

Therefore:

```text
Frame conversion: N/A
```

The monitor does not perform body-frame → NED conversion.

---

## 12. Validity Behaviour

### Timestamp validity

For the current v0 monitor:

- A missing/invalid stream transaction is not treated as a new timestamp.
- The monitor processes a sample only when the stream transaction is valid/accepted.
- The first valid timestamp initializes the stream.
- A negative timestamp is invalid in the Python behavioural model.
- An out-of-order timestamp is rejected.
- A duplicate timestamp is rejected by default.
- A newer timestamp is accepted.

### No fabricated data

The monitor never:

- fabricates a sensor timestamp
- interpolates a missing timestamp
- substitutes a GNSS measurement
- modifies source sensor data

It only reports timing integrity.

---

## 13. Threshold Mapping

The mapping connects the measured Week 3 timing to the Week 4 hardware configuration.

### IMU

```text
Topic:             sensor_combined
Field:             timestamp
Median dt:         4,000 µs
Gap rule:          dt > 8,000 µs
Configuration:     imu_gap_limit_us = 8000
```

### GNSS

```text
Topic:             vehicle_gps_position
Field:             timestamp
Median dt:         32,000 µs
Gap rule:          dt > 64,000 µs
Configuration:     gnss_gap_limit_us = 64000
```

### GNSS stale

```text
Reference field:   vehicle_gps_position.timestamp
Stale rule:        current_time - last_accepted_gnss_timestamp > 96,000 µs
Configuration:     gnss_stale_limit_us = 96000
```

These are evidence-backed v0 thresholds derived from the Week 3 measured median intervals.

They remain runtime-configurable and should be revalidated against a second independent real log before RTL requirement freeze.

---

## 14. Hardware Output Mapping

The monitor's internal results are mapped to simple software-consumable outputs.

| Monitor result | Meaning | Output type |
|---|---|---|
| `imu_gap` | IMU interval exceeded threshold | Event flag |
| `gnss_gap` | GNSS interval exceeded threshold | Event flag |
| `gnss_stale` | GNSS age exceeded threshold | Event flag |
| `duplicate` | Timestamp equal to previous accepted timestamp | Event flag |
| `out_of_order` | Timestamp lower than previous accepted timestamp | Event flag |
| `integrity_stream_state` | `INIT/NOMINAL/DEGRADED/FAULT` | Aggregate status |
| `*_count` | Historical number of detected events | Counter |

---

## 15. Register/Control Mapping Concept

The conceptual memory-mapped interface contains:

| Register | Access | Meaning |
|---|---|---|
| `CONTROL` | RW | Enable/reset/clear-fault control |
| `STATUS` | RO | Aggregate state + active flags |
| `IMU_GAP_LIMIT_US` | RW | IMU gap threshold |
| `GNSS_GAP_LIMIT_US` | RW | GNSS gap threshold |
| `GNSS_STALE_LIMIT_US` | RW | GNSS stale threshold |
| `IMU_GAP_COUNT` | RO | IMU gap count |
| `GNSS_GAP_COUNT` | RO | GNSS gap count |
| `GNSS_STALE_COUNT` | RO | GNSS stale count |
| `DUPLICATE_COUNT` | RO | Duplicate count |
| `OUT_OF_ORDER_COUNT` | RO | Out-of-order count |
| `IMU_LAST_TS` | RO | Last accepted IMU timestamp |
| `GNSS_LAST_TS` | RO | Last accepted GNSS timestamp |

The physical bus/protocol remains TBD.

---

## 16. Mapping Status

### Frozen for current v0

- [x] Hardware input boundary = uORB
- [x] IMU source = `sensor_combined.timestamp`
- [x] GNSS source = `vehicle_gps_position.timestamp`
- [x] Primary unit = µs
- [x] No hardware-side µs → ns conversion
- [x] `timestamp` is the primary timing signal
- [x] Gap/stale thresholds are runtime-configurable
- [x] Timing-only integrity scope
- [x] NED conversion not applicable
- [x] Flags + aggregate state + counters as outputs

### Extension / validation still open

- [ ] Confirm exact `timestamp_sample` field availability/placement for each selected topic from the recorded field list
- [ ] Add `vehicle_attitude.timestamp` monitoring
- [ ] Validate thresholds on a second independent real log
- [ ] Final physical bus/protocol
- [ ] Final MCU vs FPGA decision

---

## 17. Evidence and Implementation References

Measured source streams:

```text
data/sitl/sample_csv/sample_sensor_combined_0.csv
data/sitl/sample_csv/sample_vehicle_gps_position_0.csv
```

Golden model:

```text
src/integrity_observer/timestamp_health_monitor.py
```

Replay:

```text
scripts/replay_timestamps.py
```

Tests:

```text
tests/test_timestamp_health_monitor.py
```

Current verification result:

```text
13 automated tests passed

Real chronological replay:
IMU gaps       = 18
GNSS gaps      = 1
GNSS stale     = 1
Duplicates     = 0
Out-of-order   = 0
Final state    = NOMINAL
```

---

## 18. Mapping Principle

The core rule for this hardware block is:

```text
Observe the real PX4 internal timestamp
        ↓
Do the minimum deterministic timing checks
        ↓
Report timing health
        ↓
Keep system-level response in software
```

No additional hardware processing is justified by the current Week 4 evidence.

---

**Integration note (Person D, 2026-08-25):** like `docs/week4_report_H.md`, the referenced implementation files
(`src/integrity_observer/timestamp_health_monitor.py`, `scripts/replay_timestamps.py`,
`tests/test_timestamp_health_monitor.py`) and the `data/sitl/sample_csv/*.csv` datasets
are **not present in this repository or any branch** as of this commit — this mapping
document itself has been added and reviewed, but the code it describes has not been
independently verified here.
