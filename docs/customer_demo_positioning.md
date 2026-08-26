# Customer Demo Positioning: the EKF, Framed Correctly

Addresses the open "present estimator in the customer demo" item
(`ROADMAP.md`, Person N Week4) by recording a proposed framing — from N,
reviewed by D against this project's own measured data. **Not yet
confirmed by the whole team (2026-08-26 correction: this doc originally
called it "the agreed framing"; it's a proposal pending H/N/A
confirmation, not settled.)**

## The proposed framing

**Do not present the 2D EKF as "our navigation estimate" or a
replacement for PX4's own EKF2.** If it's framed that way, the natural
customer question is "why did your estimate disagree with PX4's by
11+ meters during that maneuver?" — a question we can answer honestly
(see `docs/px4_comparison.md`), but one that puts the demo on the back
foot arguing position-accuracy nuance instead of showcasing what the
system is actually for.

**Instead, present it as the residual generator inside a certifiable
Integrity Watchdog:**

> "Our system is a certifiable, hardware-isolated Integrity Watchdog.
> To detect faults that timing-only monitors miss — slow sensor drift,
> spoofed GPS jumps — the watchdog runs a lightweight, certifiable 2D
> observer under the hood to generate innovation residuals."

This keeps the pitch on fault-detection performance (where our numbers
are genuinely strong) rather than pose-tracking accuracy (where a 2D
linear filter was never going to out-track PX4's full 3D EKF2 on
extreme maneuvers, and we've already documented why —
`docs/px4_comparison.md`'s operational-envelope section).

## Why this works, with the real numbers behind it

- **Detection performance to lead with**: 100% fault detection (6/6
  synthetic scenarios), 0.00% false alarms on the nominal baseline
  (`docs/week4_ml_determination.md`), detection latency 0.20s–0.82s.
- **Faster than PX4's own status reporting**: 250 Hz evaluation vs.
  PX4's measured ~1.24 Hz `estimator_status_flags` publication rate,
  >99% agreement once converged (`docs/px4_status_differentiation.md`).
- **What the framing correctly avoids inviting**: a pose-accuracy
  comparison during the one flight segment where we know we lose it.
  Inside the ~30s violent-maneuver window in `run_01.ulg`, EKF-vs-PX4
  disagreement is **1152.65cm RMSE, up to 2626.21cm (26.26m) max** —
  not the smaller "6m" figure originally proposed for this example.
  Outside that window, our filter's accuracy (49.56cm RMSE) already
  matches PX4's own error floor (50.13cm) almost exactly, and that's
  the more representative number if position accuracy comes up at all —
  the watchdog framing just means it shouldn't need to.
- **Consistent with the frozen-parameters/standalone-EKF3D proposals**
  made the same day, also pending team confirmation: we're not chasing
  better pose-tracking accuracy
  for v0, we're shipping a fault detector that happens to use a 2D
  filter's innovations as one of its inputs. The positioning matches
  the engineering scope, not just marketing convenience.

## What this does not change

This is a proposed presentation framing, not a scope or architecture
change. `src/ekf.py` and the frozen `src/integrity_monitor.py` are
unchanged. It also doesn't resolve the demo itself — actual delivery
still depends on the customer track producing a design-partner
conversation to present to (`ROADMAP.md`'s Week4 decision gate).
