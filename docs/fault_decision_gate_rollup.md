# Week 4 Decision-Gate Fault Rollup

## Current benchmark result

Based on the team's recorded A-side benchmark results:

- Fault types detected: **6 / 6**
- Current synthetic benchmark detection: **100%**
- Synthetic benchmark misses: **0**
- Untested combinations: simultaneous/multi-fault combinations outside the registered scenario set

## Detection delay

- Step/timing faults: **0.20–0.82 s**
- Slow bias drift: **7.2 s**

The slow-bias result is expected to take longer because the fault itself develops gradually.

## False alarms

- Synthetic benchmark: **0%**
- Initial convergence on the one real log: **~3.61%**

The real-log convergence false-alarm figure must not be rounded to zero.

## What the project adds beyond PX4 status

The defensible value proposition is **independent verification**, not a claim that the system always detects faults PX4 misses.

Two concrete layers are different:

1. The software integrity detector provides an independent statistical second opinion.
2. The hardware timing monitor observes PX4 stream timing at the uORB boundary, below the normal software response stack.

Therefore the system can detect a timing-pipeline problem that would not be independently reported by trusting the same PX4 software pipeline.

## Remaining decision

The technical evidence supports continuing engineering, but the final **continue / narrow / pivot / stop** decision is gated on the customer track.

No customer outcome is invented in this document.

---

**Integration note (Person D, 2026-08-26):** received from Person H.
Every number here checked against its source and confirmed accurate:
6/6 and 100%/0% from `docs/fault_detection_rules.md` and
`docs/week4_ml_determination.md`, 0.20-0.82s and 7.2s from the same,
3.61% from `docs/week3_report_A.md` §3. The explicit refusal to round
3.61% to zero is exactly right and consistent with this project's own
practice elsewhere (`docs/px4_status_differentiation.md` §1 makes the
same point). Closes the Week4 decision-gate's fault-detection/delay/
false-alarm rollup item, which had been sitting unrolled-up despite the
underlying numbers existing since Week3/4.
