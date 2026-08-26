# Week 4 — Timestamp & Stream-Health Monitor Validation

## Objective

Week 4 implements and verifies a behavioural model of a timestamp and stream-health monitor using the timing characteristics observed from the PX4/SITL data collected during Week 3.

The monitor detects:
- IMU timestamp gaps
- GNSS timestamp gaps
- GNSS staleness
- duplicate timestamps
- out-of-order timestamps

It also maintains a health state and event counters.

## Thresholds

| Parameter | Threshold |
|---|---|
| IMU gap | 8,000 us (8 ms) |
| GNSS gap | 64,000 us (64 ms) |
| GNSS stale | 96,000 us (96 ms) |

## Implementation

Golden Model: `src/integrity_observer/timestamp_health_monitor.py`

Health states: `INIT`, `NOMINAL`, `DEGRADED`, `FAULT`

The model tracks previous timestamps, the last accepted GNSS timestamp, event flags, and event counters.

### Fault behaviour

A timestamp interval above the configured gap threshold produces a degraded condition.

A timestamp equal to the previous timestamp is reported as a duplicate.

A timestamp smaller than the previous timestamp causes `FAULT`.

GNSS becomes stale when the current simulated time is more than 96 ms beyond the last accepted GNSS timestamp.

Temporary timing anomalies can recover to `NOMINAL` when healthy samples resume.

## Automated Unit Verification

Test file: `tests/test_timestamp_health_monitor.py`

13 unit tests were implemented covering:

1. First IMU sample initialization
2. Normal IMU stream
3. Normal GNSS stream
4. IMU gap
5. GNSS gap
6. GNSS stale
7. Duplicate IMU timestamp
8. Duplicate GNSS timestamp
9. Out-of-order IMU timestamp
10. Out-of-order GNSS timestamp
11. Recovery from IMU gap
12. Reset behaviour
13. Independent event counters

Command: `python3 -m pytest -v`

Result: 13 passed in 0.07s

## Real PX4/SITL Replay

Data used:
- `sample_sensor_combined_0.csv`
- `sample_vehicle_gps_position_0.csv`

Dataset sizes:
- IMU: 66,247 samples
- GNSS: 8,041 samples

The first replay verified gap and ordering detection:
- IMU gaps: 18
- GNSS gaps: 1
- Duplicates: 0
- Out-of-order: 0

A chronological replay was then implemented so IMU and GNSS events are processed according to their timestamps.

### Chronological Replay Results

| Event | Count |
|---|---:|
| IMU gaps | 18 |
| GNSS gaps | 1 |
| GNSS stale | 1 |
| Duplicates | 0 |
| Out-of-order | 0 |

Final health state: `NOMINAL`

One GNSS stale event was detected around timestamp 381,712,000 us, together with a GNSS gap condition.

This demonstrates the distinction between:
- **GNSS gap**: the interval between consecutive GNSS timestamps exceeded 64 ms.
- **GNSS stale**: the system went more than 96 ms without a fresh GNSS timestamp.

## Timestamp Ordering

The real dataset showed:
- Duplicate timestamps: 0
- Out-of-order timestamps: 0

No timestamp ordering corruption was observed in the replayed streams.

## Verification Chain

PX4/SITL log → Week 3 timing analysis → threshold selection → behavioural specification → Python Golden Model → 13 automated unit tests → chronological real-log replay → event detection and health-state verification

The Python Golden Model is now the software reference model for the next hardware/RTL implementation stage.

## Week 4 Completion Assessment

Completed:
- [x] Timing requirements derived from Week 3 data
- [x] Timestamp-health specification
- [x] Python Golden Model
- [x] Health-state logic
- [x] Gap detection
- [x] Duplicate detection
- [x] Out-of-order detection
- [x] GNSS stale detection
- [x] Event counters
- [x] Reset behaviour
- [x] 13 automated unit tests
- [x] 13/13 tests passing
- [x] Real PX4/SITL replay
- [x] Chronological replay
- [x] Results documented

## Status

Week 4 software/behavioural verification is complete.

The next engineering phase is hardware/RTL implementation and verification of the same behaviour. The Python Golden Model should be retained as the reference model against which the RTL is tested.

---

**Integration note (Person D, 2026-08-25):** this report was supplied as text by Person H; the referenced implementation (`src/integrity_observer/timestamp_health_monitor.py`), test file (`tests/test_timestamp_health_monitor.py`), and sample datasets (`sample_sensor_combined_0.csv`, `sample_vehicle_gps_position_0.csv`) are **not present in this repository or any branch** as of this commit — only this write-up and the accompanying spec (`docs/timestamp_stream_health_monitor_spec.md`, since revised to a more decision-resolved iteration, plus the new `docs/timestamp_monitor_px4_mapping.md`) were provided. Unlike Person A's Week4 work (merged from `origin/AIML`, independently rerun and verified in this environment), the "13/13 tests passing" and replay results above are H's own reported results, not independently reproduced here. H should push the actual code/tests/data to a branch so they can be verified and merged the same way A's was.

**Update (Person D, 2026-08-26): the replay numbers above are now independently confirmed from raw data.** The user supplied the actual `.ulg` file this report's replay was run on (`16_11_38.ulg`, 265.4s, `sensor_combined`=66,247 samples, `vehicle_gps_position`=8,041 samples — exact match to this report's figures). D ran `scripts/validate_ulog_thresholds.py` against it directly via `pyulog`, independent of any pre-converted CSVs or H's own tooling: **18 IMU gaps > 8ms, 1 GNSS gap > 64ms (at 381,612,000 -> 381,712,000 us), 1 GNSS stale event (same window), 0 duplicates, 0 out-of-order — exact match to every number in this report**, including the specific gap timestamp. The 13/13 unit-test claim and the golden-model code itself remain unverified (still absent from the repo), but the real-log replay numbers in this document are no longer just H's own reported result — they're independently reproduced. See `docs/second_log_validation.md`'s 2026-08-26 update for the fuller picture of which real flights this project has actually used as evidence.
