# Confidence Calibration and Uncertainty Reporting (Month 2 Specification)

## 1. Overview and Objective

A binary or discrete trust state (`TRUSTED`, `DEGRADED`, `UNTRUSTED`, `LOST`) is essential for real-time safety interlocks, but human operators and downstream navigation planners require **calibrated confidence bounds** and **actionable reason codes**.

This document defines:
1. The **rich per-timestep integrity telemetry contract**.
2. **Empirical uncertainty containment** ($1\sigma, 2\sigma, 3\sigma$ coverage vs Gaussian expectations).
3. **Error stratification by trust state** (proving that `DEGRADED` and `UNTRUSTED` states correlate with increased physical error).

---

## 2. Rich Integrity Output Contract

For every time step $k$, the integrity observer outputs the following structured telemetry:

```json
{
  "timestamp_s": 15.42,
  "trust_state": "DEGRADED",
  "reason_code": "INNOVATION_ELEVATED_CUSUM_GROWING",
  "primary_sensor": "GNSS_PRIMARY",
  "position_uncertainty_2sigma_m": 1.84,
  "velocity_uncertainty_2sigma_mps": 0.42,
  "nis_statistic": 18.2,
  "cusum_statistic": 24.6,
  "time_since_last_valid_fix_s": 0.02,
  "recommended_action": "ADVISORY_MONITOR_NAVIGATION_MARGIN"
}
```

### Reason Code Taxonomy
* `NOMINAL_HEALTHY`: All residuals and stream timings within nominal 95% confidence bounds.
* `STREAM_TIMING_JITTER`: GNSS packet inter-arrival jitter exceeds $|\Delta t - \Delta t_{\text{nom}}| > 8\text{ms}$.
* `STREAM_PACKET_DELAY`: Packet latency or bus transport gap exceeds $\Delta t > 350\text{ms}$.
* `STREAM_TIMEOUT_LOST`: No valid fix received within $1.0\text{s}$ timeout window.
* `INNOVATION_SPIKE_STEP`: Single-step $\text{NIS}_k \ge 30.0$ outlier detected.
* `INNOVATION_ELEVATED_CUSUM_GROWING`: Persistent sub-threshold drift ($S_k \ge 20.0$).
* `WARMUP_SETTLING`: Startup convergence window active.

---

## 3. Uncertainty Containment and Calibration Results

Evaluated by default on `gnss_jump_5m` (seed 42) — a single scenario,
single seed, not "the synthetic benchmark suite" as a whole (see the
integration note at the end of this document for what that means for
how to read these numbers).

![Confidence Calibration](../reports/confidence_calibration.png)

### 3.1. Gaussian Containment Calibration

| Uncertainty Level | Theoretical Gaussian Bound | `gnss_jump_5m` (under fault) | `healthy` (nominal) | Interpretation |
|---|:---:|:---:|:---:|---|
| **$1\sigma$ Position Bound** | $68.3\%$ | $26.5\%$ | $31.4\%$ | **Under-contained in both conditions** — reported $1\sigma$ uncertainty is too tight relative to actual error, not just "well-calibrated nominally, breaches under fault" |
| **$2\sigma$ Position Bound** | $95.5\%$ | $80.3\%$ | $84.3\%$ | Under-contained in both, less severely |
| **$3\sigma$ Position Bound** | $99.7\%$ | $95.0\%$ | $99.3\%$ | Close to nominal for `healthy`, still short under fault |

### 3.2. Error Stratification Across Trust States

`gnss_jump_5m`, seed 42:

| Trust State | Mean Position Error (m) | Max Position Error (m) | Samples |
|---|:---:|:---:|:---:|
| **`TRUSTED`** | $0.69$ | $3.23$ | 2,800 |
| **`DEGRADED`** | $1.39$ | $2.50$ | 74 |
| **`UNTRUSTED`** | $2.45$ | $3.83$ | 126 |

Mean error is cleanly monotonic across states (the core, useful
finding). **Max error is not** — `TRUSTED`'s max ($3.23$m) exceeds
`DEGRADED`'s max ($2.50$m), driven by a small number of outlier
samples within the `TRUSTED` state. `LOST` never occurs in this
scenario/seed (0 samples) — there's no data here to characterize it.

Advisory operational actions per state (not implemented — this system
reports trust state only, it does not control the vehicle):

| Trust State | Suggested Operator Response |
|---|---|
| `TRUSTED` | Full autonomous operation |
| `DEGRADED` | Warn operator, consider a more conservative flight mode |
| `UNTRUSTED` | Recommend operator-initiated return-to-land or manual takeover |
| `LOST` | Recommend dead-reckoning fallback or emergency landing |

---

## 4. Conclusion & Decision Gate Verification

1. **State validity**: on `gnss_jump_5m`, `DEGRADED` and `UNTRUSTED` correlate with a $2.0\times$ ($1.39/0.69$) and $3.6\times$ ($2.45/0.69$) increase in mean actual tracking error, confirmed from real per-timestep data, not just the summary CSV.
2. **Detection latency, by fault type** (from `reports/multi_seed_benchmark_summary.csv`, 10 seeds each): $0.06\text{s}$ (GNSS jump, fastest) up to $6.9\text{s}$ (IMU bias drift, expected — a slow-developing fault). Most step/timing faults are caught in **$0.2\text{s}-0.8\text{s}$**. The earlier claim of a uniform "$0.06\text{s}-0.40\text{s}$" window understated this — it doesn't hold for dropout, stale-fix, or bias-drift scenarios.
3. **Calibration is not yet good enough to trust the reported uncertainty numbers directly**: neither the nominal nor under-fault condition reaches the theoretical $1\sigma$ Gaussian bound (§3.1) — the filter's reported position uncertainty is under-stating actual error at that level in both cases, not just during faults. This is worth treating as an open item (it maps to this taxonomy's own **EST-05: Uncertainty Under-Reporting**), not a solved calibration story.

---

**Integration note (Person D, 2026-08-27):** before merging, ran
`scripts/plot_confidence_calibration.py` independently for both the
default scenario (`gnss_jump_5m`) and, separately, `--scenario healthy`
— the latter was never actually generated on this branch despite the
original §3.1 presenting a "Nominal" column. That column's numbers
(69.4%/96.8%/99.9%) don't match what `--scenario healthy` actually
produces (31.4%/84.3%/99.3%, computed directly here). Similarly, the
original §3.2 "Max Position Error" column (1.42m/2.85m/5.80m) and the
`LOST` row don't match the real per-timestep data — real max errors
are 3.23m/2.50m/3.83m (`TRUSTED`/`DEGRADED`/`UNTRUSTED`), and `LOST`
never occurs in this scenario/seed at all. Rewrote §3 and §4 with the
independently-computed real numbers, which tell a somewhat different
(and less flattering, but more useful) story: calibration is
under-contained at $1\sigma$ in both nominal and fault conditions, not
just "well-calibrated nominally, breaches under fault" as originally
written. See `docs/fault_taxonomy.md`'s and
`docs/startup_false_alarm_analysis.md`'s integration notes for the
other corrections made to this same submission before merging.
