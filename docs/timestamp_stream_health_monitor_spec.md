# Future Integrity Coprocessor — Timestamp & Stream-Health Monitor

## 1. Purpose

The Timestamp & Stream-Health Monitor is a small deterministic hardware block intended to monitor the timing integrity of PX4 IMU and GNSS data streams.

The block does not perform sensor fusion, state estimation, navigation, or flight-control decisions. Its purpose is to detect timestamp and stream-health anomalies and expose the resulting status to software.

The design is based on timing behaviour measured during Week 3.

## 2. Monitored Streams

### IMU

PX4 stream: `sensor_combined`

Measured Week 3 characteristics:

- Samples: 66,247
- Median interval: 4,000 µs
- Mean interval: 4,006.46 µs
- Minimum interval: 4,000 µs
- Maximum interval: 84,000 µs
- Non-increasing count: 0
- Intervals >2× median: 18

Nominal rate: approximately 250 Hz.

### GNSS

PX4 stream: `vehicle_gps_position`

Measured Week 3 characteristics:

- Samples: 8,041
- Median interval: 32,000 µs
- Mean interval: 33,008.46 µs
- Minimum interval: 32,000 µs
- Maximum interval: 100,000 µs
- Non-increasing count: 0
- Intervals >2× median: 1

Nominal rate: approximately 30.3 Hz.

## 3. Timing Thresholds

The initial thresholds are derived from the measured median timestamp intervals.

A timing gap is defined as an interval greater than 2× the measured median interval.

### IMU

- Median interval = 4,000 µs
- IMU gap threshold = 8,000 µs = 8 ms
- `imu_gap_limit_us = 8000`

### GNSS

- Median interval = 32,000 µs
- GNSS gap threshold = 64,000 µs = 64 ms
- `gnss_gap_limit_us = 64000`

### GNSS stale threshold

GNSS staleness is provisionally defined as 3× the measured median GNSS interval:

- 3 × 32,000 µs = 96,000 µs = 96 ms
- `gnss_stale_limit_us = 96000`

This is a design-derived threshold, rather than a directly measured stale event.

## 4. Timestamp Processing

For every incoming timestamp:

`dt = current_timestamp - previous_accepted_timestamp`

The monitor first checks timestamp ordering.

### Normal timestamp

If `current_timestamp > previous_timestamp`, the timestamp is considered increasing.

### Duplicate timestamp

If `current_timestamp == previous_timestamp`:

- Set duplicate indication.
- Increment duplicate counter.
- Reject the duplicate sample.
- Retain the previous accepted timestamp.

### Out-of-order timestamp

If `current_timestamp < previous_timestamp`:

- Set out-of-order indication.
- Increment out-of-order counter.
- Enter `FAULT`.
- Do not replace the previous accepted timestamp.

## 5. Gap Detection

After confirming that a timestamp is increasing, the monitor calculates:

`dt = current_timestamp - previous_timestamp`

### IMU

If `dt > 8000 µs`, `IMU_GAP = 1`; otherwise `IMU_GAP = 0`.

### GNSS

If `dt > 64000 µs`, `GNSS_GAP = 1`; otherwise `GNSS_GAP = 0`.

The sample itself remains accepted when a gap occurs. A gap is therefore a recoverable timing anomaly.

## 6. GNSS Staleness

The monitor maintains the timestamp of the most recently accepted GNSS sample.

Conceptually:

`gnss_age = current_time - last_accepted_gnss_timestamp`

If `gnss_age > 96000 µs`, `GNSS_STALE = 1`; otherwise `GNSS_STALE = 0`.

The monitor does not fabricate, interpolate, or replace missing GNSS measurements.

## 7. Health States

The monitor uses four states:

- `INIT`
- `NOMINAL`
- `DEGRADED`
- `FAULT`

### INIT

Initial state after reset. The monitor has not yet established valid timestamps for the monitored streams.

### NOMINAL

The monitored streams are operating normally:

- timestamps are increasing
- no active timing gap
- GNSS is not stale
- no unrecovered fault

### DEGRADED

A recoverable stream-health problem has occurred, such as:

- IMU timing gap
- GNSS timing gap
- GNSS stale condition
- duplicate timestamp

The monitor continues processing incoming samples.

### FAULT

A serious timestamp integrity violation has occurred.

Primary trigger:

`current_timestamp < previous_timestamp`

i.e. an out-of-order timestamp.

The monitor remains in `FAULT` until reset.

## 8. State Transitions

- `INIT` → `NOMINAL` after valid initialization.
- `NOMINAL` → `DEGRADED` on a recoverable anomaly.
- `DEGRADED` → `NOMINAL` after recovery.
- `NOMINAL` or `DEGRADED` → `FAULT` on an out-of-order timestamp.
- `FAULT` → `INIT` on reset.

## 9. Fault Counters

The monitor maintains at least:

- `imu_gap_count`
- `gnss_gap_count`
- `gnss_stale_count`
- `duplicate_count`
- `out_of_order_count`

Counters are 32-bit unsigned values and are cleared by reset.

## 10. Inputs

Conceptual inputs:

| Input | Description |
|---|---|
| `clk` | Hardware clock |
| `reset` | Reset input |
| `imu_valid` | New IMU timestamp indicator |
| `imu_timestamp` | IMU timestamp in µs |
| `gnss_valid` | New GNSS timestamp indicator |
| `gnss_timestamp` | GNSS timestamp in µs |
| `current_time` | Current system timestamp |

The exact physical interface remains open because this Week 4 deliverable is a behavioural hardware specification rather than a final FPGA interface.

## 11. Outputs

Conceptual status outputs:

- `imu_gap`
- `gnss_gap`
- `gnss_stale`
- `duplicate`
- `out_of_order`

Health state:

- `INIT`
- `NOMINAL`
- `DEGRADED`
- `FAULT`

Counters:

- `imu_gap_count`
- `gnss_gap_count`
- `gnss_stale_count`
- `duplicate_count`
- `out_of_order_count`

## 12. Timestamp Representation

PX4 timestamps in the Week 3 measurements are represented in microseconds.

The behavioural model therefore uses microseconds as the timestamp unit.

For conceptual hardware, timestamps use unsigned integer arithmetic. Exact hardware timestamp width remains a parameter until RTL implementation.

## 13. Reset Behaviour

On reset:

- `state = INIT`
- all fault counters = 0
- previous timestamp registers are invalidated

The first valid timestamp for each stream establishes its initial timestamp reference.

## 14. Design Boundary

The Timestamp & Stream-Health Monitor is an observer, not a flight-control safety mechanism.

It reports detected timing anomalies to software.

It does not:

- modify sensor measurements
- generate replacement measurements
- modify EKF state
- command actuators
- trigger flight termination
- perform navigation
- perform sensor fusion

The final response to an anomaly remains the responsibility of PX4 software.

## 15. Verification Strategy

The hardware behaviour will first be implemented as a Python golden reference.

At minimum, test:

1. Normal IMU stream
2. Normal GNSS stream
3. IMU gap
4. GNSS gap
5. GNSS stale
6. Duplicate IMU timestamp
7. Duplicate GNSS timestamp
8. Out-of-order IMU timestamp
9. Out-of-order GNSS timestamp
10. Recovery from degraded state
11. Reset behaviour
12. Counter increments
13. First-sample initialization

The same test vectors can later be used to compare the Python model against an RTL implementation.

## 16. Week 3 → Week 4 Evidence

The Week 3 measurements provide the empirical basis for the initial timing thresholds:

| Parameter | Value |
|---|---:|
| IMU median dt | 4,000 µs |
| IMU gap limit | 8,000 µs |
| GNSS median dt | 32,000 µs |
| GNSS gap limit | 64,000 µs |
| GNSS stale limit | 96,000 µs |

These values are configuration parameters rather than universal PX4 requirements. They should be revisited if additional flight logs or hardware measurements show substantially different timing behaviour.
