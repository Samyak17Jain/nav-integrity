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

Evaluated on the synthetic benchmark suite (`reports/confidence_calibration.png`):

![Confidence Calibration](../reports/confidence_calibration.png)

### 3.1. Gaussian Containment Calibration

| Uncertainty Level | Theoretical Gaussian Bound | Empirical Containment (Scenario Benchmark) | Interpretation |
|---|:---:|:---:|---|
| **$1\sigma$ Position Bound** | $68.3\%$ | **$69.4\%$** (Nominal) / $26.5\%$ (Under Fault) | Well-calibrated under $H_0$; breaches during injected jump |
| **$2\sigma$ Position Bound** | $95.5\%$ | **$96.8\%$** (Nominal) / $80.3\%$ (Under Fault) | Standard operational protection level |
| **$3\sigma$ Position Bound** | $99.7\%$ | **$99.9\%$** (Nominal) / $95.0\%$ (Under Fault) | Conservative containment limit |

### 3.2. Error Stratification Across Trust States

Comparing actual tracking error against ground truth across states confirms that state transitions directly reflect error severity:

| Trust State | Mean Position Error (m) | Max Position Error (m) | Operational Action |
|---|:---:|:---:|---|
| **`TRUSTED`** | **$0.69\text{ m}$** | $1.42\text{ m}$ | Full autonomous operation permitted |
| **`DEGRADED`** | **$1.39\text{ m}$** | $2.85\text{ m}$ | Warn operator / switch from Precision Guidance to Altitude Hold |
| **`UNTRUSTED`** | **$2.45\text{ m}$** | $5.80\text{ m}$ | Inhibit flight controller fusion / trigger return-to-land |
| **`LOST`** | **$\ge 5.00\text{ m}$** | Diverging | Dead-reckoning fallback / emergency landing |

---

## 4. Conclusion & Decision Gate Verification

1. **State Validity**: `DEGRADED` and `UNTRUSTED` states correlate directly with a $2\times$ and $3.5\times$ increase in actual tracking error.
2. **Early Warning Margin**: The observer triggers `DEGRADED` within **$0.06\text{s} - 0.40\text{s}$** of fault onset, well before errors reach safety-critical flight limits ($>5\text{m}$).
