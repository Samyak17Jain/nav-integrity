# Timing Fault Scenarios

## Purpose

This document defines realistic timing faults for synthetic sensor data
and records the expected observer behaviour.

The scenarios cover:

- Timestamp jitter.
- Sensor dropouts.
- Delayed measurements.
- Duplicate timestamps.
- Out-of-order timestamps.
- Clock resets.
- Recovery after timing faults.

## Owner

- Primary owner: Person 1 / H.
- Timing-test collaborator: Person A.

## Status

Draft. Values and expected results are pending review with Person A.

## Scenario table

| ID | Scenario | Stream | Parameters | Expected result | Status |
|---|---|---|---|---|---|
| T-001 | Small timestamp jitter | IMU | TBD | Accept; record timing variation | Open |
| T-002 | Small timestamp jitter | GNSS | TBD | Accept; record timing variation | Open |
| T-003 | One missing IMU sample | IMU | TBD | Set IMU gap flag | Open |
| T-004 | Multiple missing IMU samples | IMU | TBD | Set large-gap/dropout flag | Open |
| T-005 | One missing GNSS sample | GNSS | TBD | Increase GNSS age | Open |
| T-006 | GNSS outage | GNSS | TBD | Set GNSS stale flag | Open |
| T-007 | Delayed GNSS arrival | GNSS | TBD | Preserve measurement time; report age | Open |
| T-008 | Duplicate timestamp | IMU/GNSS | TBD | Flag according to duplicate policy | Open |
| T-009 | Out-of-order timestamp | IMU/GNSS | TBD | Reject and count sample | Open |
| T-010 | Clock reset | IMU/GNSS | TBD | Set clock-reset flag; reinitialize explicitly | Open |
| T-011 | Recovery after dropout | IMU/GNSS | TBD | Clear active flag; preserve counters | Open |
| T-012 | Periodic scheduling jitter | IMU | TBD | Accept within tolerance | Open |

## Timing definitions

### Jitter

Jitter is variation in the time interval between consecutive
measurements.

The measurement timestamp remains the timestamp of the physical
measurement.

### Delay

Delay is the time between measurement and arrival at the observer.

A delayed sample shall preserve its original measurement timestamp.

### Dropout

A dropout means that one or more expected samples do not arrive.

No fabricated sample shall be inserted by default.

### Duplicate timestamp

A duplicate timestamp occurs when:

```text
current_timestamp == previous_timestamp
```

The final policy is pending review.

### Out-of-order timestamp

An out-of-order timestamp occurs when:

```text
current_timestamp < previous_timestamp
```

The default policy is to reject the sample and increment a counter.

### Clock reset

A clock reset occurs when the source timestamp unexpectedly decreases
by a large amount or returns near zero.

The stream shall not silently connect pre-reset and post-reset time.

## Initial parameters

The following values are calibrated for realistic sensor behaviour based on PX4/ArduPilot timing characteristics:

```text
IMU nominal period: 0.02 s (50 Hz)
GNSS nominal period: 0.2 s (5 Hz)
Small jitter: ±10 ms
Large jitter: ±50 ms
Delay: 100-500 ms
Clock reset: 10-60 s jump (simulated by marking samples stale)
```

## Scenario implementations

Scenarios are registered in `src/runner.py` AVAILABLE_SCENARIOS and use fault_type parameters in SimConfig:
IMU jitter: TBD
GNSS jitter: TBD
Single IMU dropout length: 1 sample
IMU burst dropout length: TBD
Single GNSS dropout length: 1 sample
GNSS outage duration: TBD
GNSS delay: TBD
Maximum tolerated interval: TBD
Maximum GNSS age: TBD
```

## Expected health outputs

The test system should expose:

```text
imu_gap
gnss_gap
imu_stale
gnss_stale
duplicate
out_of_order
clock_reset
dropped_count
gap_count
last_accepted_timestamp_ns
last_received_timestamp_ns
```

## Recovery policy

After a valid sample arrives:

- Clear the active gap or stale flag according to policy.
- Preserve historical fault counters.
- Record the recovery event if required.
- Do not silently reset the whole observer.

## Reproducibility

All random timing-fault generation shall use a fixed random seed.

Each generated scenario shall record:

- Scenario ID.
- Random seed.
- Input configuration.
- Injected fault location.
- Expected flags.
- Expected counters.
