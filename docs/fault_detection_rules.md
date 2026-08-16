# Fault Detection Rules

This document captures the initial Week 2 rule-based integrity monitor used before any ML model is considered.

## State machine

The integrity monitor produces one of four states:

- TRUSTED: the solution is behaving as expected
- DEGRADED: an issue is present, but the estimator still has usable information
- UNTRUSTED: the filter is producing evidence that the solution should not be relied on
- LOST: GNSS is unavailable or effectively missing, so the solution has lost its correction input

## Rule set

### 1. GNSS dropout

If a GNSS measurement is missing or marked invalid, the state is LOST.

This is the strongest failure mode because the filter loses the correction update that keeps the estimate anchored.

### 2. Innovation threshold

When GNSS is valid, use the normalized innovation squared (NIS) from the EKF update step.

- NIS < 15.0: TRUSTED
- 15.0 <= NIS < 30.0: DEGRADED
- NIS >= 30.0: UNTRUSTED

These thresholds are calibrated to avoid false alarms in healthy scenarios (where nominal EKF noise can produce NIS values up to ~11). They provide a clear Week 2 baseline for comparison and tuning before considering adaptive or ML-based methods.

### 3. GNSS jump

A sudden large GNSS position jump can cause a high innovation even when the measurement is still marked valid. This should appear as DEGRADED or UNTRUSTED depending on how large the innovation becomes.

### 4. IMU bias drift

A gradual accelerometer bias drift should cause the innovation to rise over time. This is expected to move the state from TRUSTED toward DEGRADED and then UNTRUSTED if the bias remains large enough.

## Ownership boundary

This logic belongs to the integrity-monitor layer. The estimator math remains in the EKF, and the monitor interprets the EKF output without changing the underlying math.

## Why this is a good Week 2 baseline

This provides:

- a concrete state machine
- a path for detection-delay measurement
- a reproducible benchmark signal for rule tuning
- a clear comparison point before deciding whether ML is necessary

## Future work

The next phase is to compare these rules against PX4 status, tune thresholds with the benchmark suite, and decide if the rule baseline is sufficient for v0.
