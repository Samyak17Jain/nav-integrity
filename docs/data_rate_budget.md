# Data Rate Budget

> **Update (Week 3):** this document is the original *synthetic-scenario*
> baseline (50Hz IMU / 5Hz GNSS). Real PX4 SITL measurements now exist at
> `docs/px4_data_rate_budget_H.md` (250Hz IMU; GNSS split across
> `sensor_gps` ~1Hz and `vehicle_gps_position` ~31Hz, not yet reconciled
> into one number). The two documents have not been merged - do that
> only after the team resolves which GNSS topic is canonical (see the
> note in `docs/px4_topic_mapping.md` section 4).

## 1. Purpose

This document records the measured data rates for the current healthy
navigation-integrity scenario and derives provisional input-throughput
requirements for the future timestamp and stream-health monitor.

The current values are measured from a synthetic experiment. They are not
yet PX4 ULog or physical-sensor measurements.

---

## 2. Experiment provenance

Command:

```bash
python experiments/run_scenario.py --scenario healthy
```

Experiment directory:

```text
experiments/2026-08-14_164109_healthy
```

Scenario:

```text
healthy
```

Duration:

```text
60 seconds
```

Trajectory:

```text
constant_velocity
```

Random seed:

```text
42
```

---

## 3. Coordinate and timing conventions

- Navigation frame: local NED.
- Current 2D ordering: `[north, east]`.
- Body-frame horizontal ordering: `[forward, right]`.
- Internal timestamp convention: nanoseconds since boot.
- PX4 source timestamp convention: microseconds since system start.

PX4 timestamp conversion:

```text
timestamp_ns = timestamp_us * 1000
```

---

## 4. Measured scenario rates

The measured sample periods are:

```text
IMU period: 0.02 seconds
GNSS period: 0.2 seconds
```

The corresponding rates are:

```text
IMU rate = 1 / 0.02 = 50 Hz
GNSS rate = 1 / 0.2 = 5 Hz
```

### 4.1 Stream-rate table

| Stream | File | Rows | Duration | Effective rate | Role |
|---|---|---:|---:|---:|---|
| Raw truth + IMU | `raw_data.csv` | 3,000 | 60 s | 50 Hz | Estimator input |
| GNSS | `gnss_data.csv` | 300 | 60 s | 5 Hz | GNSS update input |
| Estimate | `estimate.csv` | 3,000 | 60 s | 50 Hz | Estimator output |

The estimator produces one output row for every IMU input row in this
scenario.

Therefore:

```text
estimator output rate = IMU input rate = 50 Hz
```

The GNSS update rate is:

```text
5 Hz
```

---

## 5. Measured file sizes

The following values are measured file sizes for the 60-second
experiment.

| File | Size | Approximate rate over 60 s | Purpose |
|---|---:|---:|---|
| `config.json` | 519 bytes | 8.7 bytes/s | Experiment configuration |
| `raw_data.csv` | 242,227 bytes | 4,037.1 bytes/s | Raw truth and IMU data |
| `gnss_data.csv` | 17,568 bytes | 292.8 bytes/s | GNSS input data |
| `estimate.csv` | 345,939 bytes | 5,765.7 bytes/s | Estimator output |
| `metrics.json` | 190 bytes | 3.2 bytes/s | Summary metrics |
| `trajectory_plot.png` | 113,559 bytes | 1,892.7 bytes/s | Visualization |

These rates are CSV or experiment-artifact storage rates. They are not
equivalent to binary sensor-interface bandwidth.

---

## 6. Input storage rate

The persisted input files are:

```text
raw_data.csv
gnss_data.csv
```

Combined input size:

```text
242,227 + 17,568 = 259,795 bytes
```

Input storage rate:

```text
259,795 / 60 ≈ 4,329.9 bytes/s
```

Therefore:

```text
input CSV storage rate ≈ 4.33 kB/s
```

This is useful for experiment storage planning.

It includes:

- Text formatting.
- Headers.
- Commas.
- Decimal representations.
- Newline characters.
- Repeated field formatting.

It shall not be used directly as the future hardware payload rate.

---

## 7. Complete artifact storage rate

The complete experiment directory size is:

```text
720,002 bytes
```

Amortized over 60 seconds:

```text
720,002 / 60 ≈ 12,000 bytes/s
```

Therefore:

```text
full experiment artifact rate ≈ 12.00 kB/s
```

This includes:

- Input CSV files.
- Estimate CSV.
- Configuration.
- Metrics.
- Plot image.

The full artifact rate is not a real-time sensor or co-processor
throughput requirement.

---

## 8. Rate classification

The following rates shall remain separate:

| Rate type | Current value | Status |
|---|---:|---|
| Physical sensor rate | Not measured | Pending PX4/physical data |
| Synthetic IMU generation rate | 50 Hz | Measured |
| Synthetic GNSS generation rate | 5 Hz | Measured |
| PX4 publication rate | Not measured | Pending PX4 log |
| PX4 logging rate | Not measured | Pending PX4 log |
| ULog extraction rate | Not measured | Pending PX4 log |
| Estimator IMU input rate | 50 Hz | Measured |
| GNSS estimator update rate | 5 Hz | Measured |
| Estimator output rate | 50 Hz | Measured |
| CSV input storage rate | 4.33 kB/s | Measured |
| Full artifact storage rate | 12.00 kB/s | Measured |

A logging rate shall not be interpreted as the physical sensor rate.
PX4 logging configuration may limit the rate at which a topic is
recorded.

---

## 9. Provisional binary payload estimate

The following is a provisional interface-size estimate. It is not a
final register map or bus-packet definition.

### 9.1 2D IMU record

| Field | Assumed representation | Bytes |
|---|---|---:|
| Timestamp | `uint64` | 8 |
| `ax` | `float32` | 4 |
| `ay` | `float32` | 4 |
| `gz` | `float32` | 4 |
| Validity/flags | `uint8` | 1 |

Provisional minimum:

```text
21 bytes per IMU record before alignment or protocol overhead
```

### 9.2 2D GNSS record

| Field | Assumed representation | Bytes |
|---|---|---:|
| Timestamp | `uint64` | 8 |
| `x` | `float32` | 4 |
| `y` | `float32` | 4 |
| Validity/flags | `uint8` | 1 |
| Fix type | `uint8` | 1 |
| Satellite count | `uint8` | 1 |
| HDOP | `float32` | 4 |
| VDOP | `float32` | 4 |

Provisional minimum:

```text
27 bytes per GNSS record before alignment or protocol overhead
```

These sizes shall be updated after the canonical source-facing and
pipeline-facing schemas are reconciled.

---

## 10. Provisional binary payload rate

Using the provisional record sizes:

### IMU

```text
50 samples/s × 21 bytes/sample
= 1,050 bytes/s
```

### GNSS

```text
5 samples/s × 27 bytes/sample
= 135 bytes/s
```

### Combined sensor input

```text
1,050 + 135
= 1,185 bytes/s
```

Therefore, the current provisional binary sensor payload rate is:

```text
approximately 1.185 kB/s
```

This excludes:

- Protocol headers.
- Packet framing.
- CRC.
- Alignment padding.
- Retries.
- Health/status messages.
- FIFO metadata.
- Bus-level overhead.

---

## 11. Provisional throughput requirement

The selected future hardware candidate is the timestamp and
stream-health monitor.

For the healthy synthetic scenario, it shall support at least:

```text
IMU input: 50 transactions/s
GNSS input: 5 transactions/s
Combined input: 55 transactions/s
Estimator output reference rate: 50 rows/s
```

For early architectural margin only, a 2x rate margin is proposed:

```text
IMU:
50 Hz × 2 = 100 transactions/s

GNSS:
5 Hz × 2 = 10 transactions/s

Combined:
110 transactions/s
```

The 2x margin is provisional. It shall be reviewed after timing-fault
and PX4-log measurements.

---

## 12. Burst and timing requirements

The healthy constant-rate scenario does not characterize burst traffic,
scheduler pauses, or data loss.

The following measurements are still required:

- Minimum observed sample interval.
- Maximum observed sample interval.
- Maximum short-term sample rate.
- Maximum burst length.
- Number of missing samples.
- Number of duplicate timestamps.
- Number of out-of-order samples.
- Largest IMU gap.
- Largest GNSS gap.
- Maximum GNSS age.
- Maximum queue occupancy.
- Recovery time after a burst.

The final hardware throughput requirement shall be based on the maximum
observed rate and burst behaviour, not only on the average healthy rate.

---

## 13. Buffering estimate

For a stream:

```text
buffer_bytes =
    data_rate_bytes_per_second × buffering_duration_seconds
```

Using the provisional combined binary input rate:

```text
buffer_bytes ≈ 1,185 × buffering_duration_seconds
```

For a 1-second buffer:

```text
buffer_bytes ≈ 1,185 bytes
```

This is before protocol overhead, metadata, alignment, and safety margin.

The final FIFO depth shall be based on:

- Maximum burst length.
- Maximum producer/consumer rate difference.
- Maximum consumer pause.
- Sample record width.
- Overflow policy.
- Required recovery behaviour.

Current FIFO depth:

```text
TBD
```

---

## 14. Hardware implications

The current healthy-scenario baseline for the future timestamp and
stream-health monitor is:

```text
IMU timestamp transactions: 50/s
GNSS timestamp transactions: 5/s
Combined timestamp transactions: 55/s
```

The block shall perform:

- Timestamp ordering checks.
- Timestamp subtraction.
- Gap detection.
- Duplicate detection.
- Out-of-order detection.
- GNSS age/staleness detection.
- Fault-counter updates.
- Health-flag generation.

The block shall not perform:

- PX4/ULog parsing.
- GNSS latitude/longitude conversion.
- Body-to-NED frame conversion.
- Full estimator propagation.
- Full EKF update.
- Logging.
- Mission-level fault response.

---

## 15. Measurement classification

### Measured

- Healthy-scenario duration: 60 s.
- IMU period: 0.02 s.
- IMU rate: 50 Hz.
- GNSS period: 0.2 s.
- GNSS rate: 5 Hz.
- IMU/input rows: 3,000.
- GNSS rows: 300.
- Estimate rows: 3,000.
- Input CSV size: 259,795 bytes.
- Input CSV storage rate: approximately 4.33 kB/s.
- Full experiment-directory size: 720,002 bytes.
- Full artifact storage rate: approximately 12.00 kB/s.

### Derived

- IMU output rate equals 50 Hz.
- GNSS update rate equals 5 Hz.
- Provisional binary IMU payload rate: approximately 1,050 bytes/s.
- Provisional binary GNSS payload rate: approximately 135 bytes/s.
- Provisional combined binary payload rate: approximately 1,185 bytes/s.
- Provisional 2x transaction margin: 110 transactions/s combined.

### Assumed

- Provisional IMU record layout.
- Provisional GNSS record layout.
- `float32` value representation.
- `uint64` timestamp representation.
- 2x early throughput margin.
- 1-second example buffer duration.

### Pending

- PX4 ULog measurement.
- Physical sensor rate.
- PX4 publication rate.
- PX4 logging rate.
- Maximum burst rate.
- Timing jitter.
- Gap statistics.
- Out-of-order statistics.
- Maximum GNSS age.
- Final binary record size.
- Protocol overhead.
- Final FIFO depth.
- Final hardware throughput requirement.

---

## 16. Limitations

This budget is based on one healthy, constant-velocity synthetic run.

It does not yet represent:

- Timing jitter.
- IMU dropouts.
- GNSS outages.
- Delayed GNSS arrival.
- Duplicate timestamps.
- Out-of-order samples.
- Sensor restart.
- PX4 scheduling variation.
- ULog logging limitations.
- Physical sensor transport overhead.
- Hardware bus framing.

Therefore, this document shall be updated after:

1. Synthetic fault-scenario measurements.
2. PX4 SITL ULog analysis.
3. Estimator timing analysis.
4. Schema reconciliation.

---

## 17. Status

Status: Baseline complete; PX4 validation pending.

The healthy synthetic scenario establishes the current baseline:

```text
IMU: 50 Hz
GNSS: 5 Hz
Combined sensor input: 55 transactions/s
Estimator output: 50 rows/s
Input CSV storage: approximately 4.33 kB/s
Provisional binary sensor payload: approximately 1.185 kB/s
```

These values are suitable for initial software and hardware partitioning.

They shall not be treated as final embedded requirements until timing
faults and PX4/SITL measurements are completed.
