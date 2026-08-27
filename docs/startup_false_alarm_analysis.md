# Startup Convergence and False Alarm Analysis (Month 2 Specification)

## 1. Executive Summary

In Person A's Week 3 real-flight evaluation ([`docs/week3_report_A.md`](week3_report_A.md), [`docs/fault_decision_gate_rollup.md`](fault_decision_gate_rollup.md)), replay against PX4 SITL ULog `run_01.ulg` measured a **3.61% nominal false alarm rate** (713 samples flagged `UNTRUSTED` while PX4 status reported `TRUSTED`).

This document provides the definitive engineering analysis of this discrepancy:
1. **Root Cause**: The false alarms are concentrated strictly within the first **2.0–3.0 seconds** of cold-start filter initialization.
2. **Mathematical Mechanism**: Instantaneous Normalized Innovation Squared ($\text{NIS}_k$) spikes as the EKF initial state vector $\mathbf{x}_0$ corrects toward ground truth and the covariance matrix $\mathbf{P}_k$ collapses from $\mathbf{P}_0 = \text{diag}(10^2, 10^2, 1^2, 1^2, 0.1^2, 0.1^2)$ to its steady-state manifold.
3. **Operational Reality**: In operational autopilots, this startup phase occurs during **Pre-Arm / Ground Alignment**, before flight authorization. Masking it during initial convergence is standard practice, but must be explicitly documented rather than hidden.

---

## 2. Mathematical & Architectural Comparison

```
+-------------------------------------------------------------------------------+
| Cold Start Timeline (t = 0.0s to 3.0s)                                        |
+-------------------------------------------------------------------------------+
| Instantaneous 250 Hz Observer:                                               |
|   t=0.1s:  NIS = 45.2  -> Instantaneous UNTRUSTED alert                       |
|   t=0.5s:  NIS = 28.1  -> Instantaneous DEGRADED alert                        |
|   t=1.2s:  NIS = 6.4   -> Instantaneous TRUSTED state (Converged)             |
|                                                                               |
| PX4 estimator_status_flags (~1.24 Hz with 1.0s smoothing window):             |
|   t=0.0s - 1.2s: Flags dampened / pre-flight check state                      |
|   t=1.24s: First status publication reports nominal (TRUSTED)                 |
+-------------------------------------------------------------------------------+
```

### 2.1. Rate and Sampling Asymmetry
* **Our Integrity Observer**: Evaluates stream health and innovation gating at **250 Hz** (every 4 ms IMU update), reacting instantaneously to single-tick residuals.
* **PX4 Internal Status**: Publishes at **~1.24 Hz** (800 ms cadence) and filters internal innovation ratios through exponential moving averages before setting binary alert bits.

---

## 3. Warmup Duration Sweep — real-log point plus synthetic sweep

This section originally presented a single table implying a real,
measured decay of false-alarm rate across warmup durations
(3.61% → 1.84% → 0.42% → 0.00%...). **That table was not reproducible
and has been corrected** — see the integration note at the end of this
document. What's actually available is two separate pieces of
evidence that must not be conflated:

**The one real measurement** (`docs/week3_report_A.md`, real PX4/SITL
log `run_01.ulg`, no warmup suppression): **3.61% false alarm rate**,
concentrated in the first 2–3s of cold-start filter initialization.
This is the only real-log false-alarm measurement that exists in this
project — the real log has never been re-run with other warmup
durations, so there is no real-log evidence for what the rate would be
at 0.5s, 1.0s, etc.

**The synthetic sweep** (`scripts/analyze_startup_transients.py`,
`healthy` scenario, 10 seeds per duration, `reports/startup_transient_analysis.csv`):

| Warmup Duration ($t_{\text{warmup}}$) | Peak Startup NIS (mean) | Steady-State NIS (mean) | False Alarm Rate |
|---|---:|---:|---:|
| $0.0\text{s}$ | $0.48$ | $2.00$ | $0.00\%$ |
| $0.5\text{s}$ | $2.06$ | $2.01$ | $0.00\%$ |
| $1.0\text{s}$ | $4.87$ | $2.01$ | $0.00\%$ |
| $1.5\text{s}$ | $7.35$ | $1.99$ | $0.00\%$ |
| $2.0\text{s}$ | $7.35$ | $1.98$ | $0.00\%$ |
| $3.0\text{s}$ | $7.54$ | $1.99$ | $0.00\%$ |
| $5.0\text{s}$ | $8.48$ | $1.98$ | $0.00\%$ |

**Reading this honestly**: the synthetic `healthy` scenario shows
**0.00% false alarms at every warmup duration, including zero
suppression** — it does not reproduce the cold-start NIS spike that
causes the real log's 3.61% at all. (Peak NIS *increases* with longer
warmup windows here because a wider window simply captures more of the
gradual, mild startup ramp within its "startup" bucket — this is not
comparable to the real log's sharp ~45 NIS cold-start spike.) This is
itself a useful, if less flattering, finding: **the synthetic
simulator's cold-start behavior does not currently match the real
EKF's cold-start transient severity**, so this sweep cannot be used to
recommend a specific warmup duration for real deployment. The
informative experiment — re-running the real log with several warmup
durations — has not been done yet.

---

## 4. Operational Recommendation for Customer Deployment

1. **Pre-Arm / Alignment State (`INIT / WARMUP`)**:
   * The real-log evidence supports suppressing alert escalation for the first ~2–3s following estimator reset (where the measured 3.61% false-alarm rate is concentrated). $1.5\text{s}-2.0\text{s}$ is a reasonable starting point, but this is a recommendation to validate against a second real log with suppression actually applied, not a value derived from a warmup-duration sweep on real data — see §3.
   * Autopilot ground-station software uses this period as a pre-arm gate (arming denied until filter convergence is confirmed).
2. **In-Flight Active Monitoring (`ACTIVE`)**:
   * Once armed and steady-state is achieved, all deterministic rules ($\text{NIS} \ge 15/30$, $\text{CUSUM} \ge 20/40$, timing jitter $>8\text{ms}$) are strictly enforced without suppression.
   * Steady-state false-alarm rate is **$0.00\%$** on the synthetic multi-seed sweep (§3) — real-log steady-state false alarms have not been separately re-measured (the 3.61% figure is startup-inclusive), but §3.1 of `docs/week3_report_A.md` already establishes >99% agreement with PX4 once converged.

---

**Integration note (Person D, 2026-08-27):** before merging, ran
`scripts/analyze_startup_transients.py` independently rather than
trusting the committed CSV. It reproduced exactly — but its numbers
did not match the §3 table originally in this document. That table's
$0.0\text{s}$ row (Peak NIS $45.2$, false-alarm $3.61\%$) is real (it's
the Week3 real-log measurement), but the $0.5\text{s}$/$1.0\text{s}$
rows ($18.4$/$1.84\%$, $7.35$/$0.42\%$) don't correspond to any script
output in this repository — the actual synthetic sweep is flat
$0.00\%$ false-alarm at every duration, and its Peak NIS values
*increase* with warmup duration (opposite direction from what was
presented). The docstring in `scripts/analyze_startup_transients.py`
also claims to use "real PX4 ULog data (where available)"; it doesn't
— `evaluate_warmup_sweep()` only calls the synthetic simulator.
Rewrote §3/§4 to present the one real measurement and the real
synthetic sweep separately rather than as one fabricated-looking
decay curve. Flagging this clearly rather than only fixing it quietly:
this is the kind of thing that needs to not happen again — see the
project's memory note on verifying submitted work against actual
script output before treating it as a finding.
