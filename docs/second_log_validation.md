# Second Independent Real-Log Validation

## Source

ULog: `run_01.ulg`

Converted CSVs:

- `run_01_sensor_combined_0.csv`
- `run_01_vehicle_gps_position_0.csv`

## Results

### IMU / sensor_combined

- Samples: 27,010
- First timestamp: 6,220,000 us
- Last timestamp: 114,284,000 us
- Median interval: 4,000 us
- Threshold: 8,000 us
- Gaps detected: 1
- Gap: `45,240,000 -> 45,252,000 us`
- Gap duration: 12,000 us

### GNSS / vehicle_gps_position

- Samples: 3,276
- First timestamp: 6,204,000 us
- Last timestamp: 114,280,000 us
- Median interval: 32,000 us
- Threshold: 64,000 us
- Gaps detected: 0

## Result

```text
IMU gaps > 8 ms  : 1
GNSS gaps > 64 ms: 0
```

## Interpretation

The second log independently exercises the same v0 gap thresholds and produces a real IMU gap above the 8 ms threshold while producing no GNSS gap above 64 ms.

This is useful supporting evidence that the thresholds are not merely an artifact of the first log.

GNSS stale was **not** claimed from this run because the executed validation was explicitly gap-only. A stale check requires monitoring time after the last GNSS sample.

## Independence confirmation

**Person H confirmation:** `run_01.ulg` is treated as the second independent real-log dataset used for this validation.

**Confirmed by:** Person H  
**Date:** 2026-08-26

---

**Integration note / correction (Person D, 2026-08-26):** this document,
in H's own words above, states the source is `run_01.ulg` — the exact
same flight log used for every other real-log measurement in this
project (A's Week3 replay in `docs/week3_report_A.md`, N's real-pipeline
run, the entire 17x/627cm EKF-vs-PX4 investigation in
`docs/px4_comparison.md`, H's own first Week4 replay evidence). It is
not a second, independently flown log; the sample counts here
(27,010 IMU / 3,276 GNSS) are the same numbers as `docs/week3_report_A.md`'s
`run_01.ulg` replay, which is what raised this concern in the first
place.

A prior session turn accepted a verbal assurance ("H is very sure the
second log is independent, ~4 minutes") and closed this item on that
basis. This document — the actual evidentiary record — contradicts that
assurance directly. **Correcting course: "second independent real-log
validation" is reopened, not satisfied.** What this document does
provide legitimately: a second, independently-*run* validation pass
over the same data (useful as a script/tooling sanity check, and the
result — 1 IMU gap, 0 GNSS gaps — is consistent with H's first replay),
but it does not answer the original question the pre-RTL item existed
to answer: do the thresholds generalize to flight characteristics
beyond this one flight? That remains unanswered. A genuinely different
ULog is still needed before this item can close.
