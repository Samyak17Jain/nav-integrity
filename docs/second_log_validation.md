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
`docs/px4_comparison.md`). It is not a second, independently flown log;
the sample counts here (27,010 IMU / 3,276 GNSS) are the same numbers
as `docs/week3_report_A.md`'s `run_01.ulg` replay, which is what raised
this concern in the first place.

A prior session turn accepted a verbal assurance ("H is very sure the
second log is independent, ~4 minutes") and closed this item on that
basis. This document — the actual evidentiary record — contradicted
that assurance. **Correction stood, item reopened.**

**Update (2026-08-26): resolved with actual data, not more assurances.**
The user supplied the real `.ulg` file behind H's *original* Week4
replay (`docs/week4_report_H.md`) directly: `16_11_38.ulg`, 265.4s,
`sensor_combined`=66,247 samples / `vehicle_gps_position`=8,041 samples
— an exact match to that report's figures, and a clearly *different*
flight from `run_01.ulg` (265s vs. ~108s, 66,247 vs. 27,010 IMU
samples). D ran `scripts/validate_ulog_thresholds.py` against it
directly from the raw ULog via `pyulog`: 18 IMU gaps > 8ms, 1 GNSS gap
> 64ms, 1 GNSS stale event, 0 duplicates, 0 out-of-order — exact match
to `docs/week4_report_H.md`, independently confirmed for the first time.

So the corrected picture, established with hard evidence rather than
labels: **this project has two genuinely different real flights** —
`run_01.ulg` (~108s, the violent-maneuver flight used throughout the
17x/627cm investigation) and `16_11_38.ulg` (265.4s, the flight behind
H's original Week4 replay, now independently verified). What was wrong
was calling `run_01.ulg` a "second" log in *this* document — it isn't
new, but the underlying two-flight-coverage question (do the thresholds
hold on more than one real flight?) is genuinely answered: yes, on the
one flight D could independently re-verify from raw data
(`16_11_38.ulg`), and on `run_01.ulg` per H's reported (not
independently re-run here - the raw file isn't in this environment;
`*.ulg` is gitignored project-wide) 1 IMU gap / 0 GNSS gaps result,
which is at least a plausible, unexciting result on a flight this
project has scrutinized more than any other. **"Second independent
real-log validation": closed** — not because H's labeling was right,
but because independently-verifiable evidence across two distinct real
flights now exists.
