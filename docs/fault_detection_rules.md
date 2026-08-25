# Fault Detection Rules (Frozen v0 Specification)

This document captures the frozen Week 4 integrity monitor rules and statistical detectors used in `src/integrity_monitor.py`.

## State Machine

The integrity monitor produces one of four real-time trust states:

- **TRUSTED**: the navigation solution is nominal and verified against sensor contracts.
- **DEGRADED**: an anomaly or timing jitter is present, but the filter retains usable corrections.
- **UNTRUSTED**: significant divergence, high innovation residuals, or accumulated drift makes the state estimate unreliable.
- **LOST**: GNSS corrections are unavailable, stale, or dropped past the timeout window (`GNSS_TIMEOUT_S = 1.0s`).

---

## Frozen Detection Rule Set

```
Priority 1: No valid GNSS fix within timeout window (1.0s)          -> LOST
Priority 2: Convergence warmup window active                         -> TRUSTED
Priority 3: NIS >= 30.0 OR CUSUM >= 40.0                             -> UNTRUSTED
Priority 4: NIS >= 15.0 OR CUSUM >= 20.0 OR Timing Anomaly           -> DEGRADED
Priority 5: Nominal conditions                                       -> TRUSTED
```

### 1. Instantaneous Normalized Innovation Squared (NIS)
Calculated from the EKF measurement update residual $\boldsymbol{\nu}_k$ and innovation covariance $\mathbf{S}_k$:
$$\text{NIS}_k = \boldsymbol{\nu}_k^T \mathbf{S}_k^{-1} \boldsymbol{\nu}_k$$

- $\text{NIS} < 15.0$: Nominal ($H_0$, $\chi^2$ 95% 2-DOF bound $\approx 5.99$, nominal noise up to ~11.0)
- $15.0 \le \text{NIS} < 30.0$: **DEGRADED**
- $\text{NIS} \ge 30.0$: **UNTRUSTED**

### 2. Cumulative Sum (CUSUM) Statistical Accumulator
For subtle, sub-threshold persistent shifts (e.g. unmodeled sensor biases or small timing offsets) that do not trigger instantaneous thresholds:
$$S_k = \max\left(0, S_{k-1} + (\text{NIS}_k - \kappa)\right)$$
where:
- $\kappa = 4.0$ (allowance parameter; $E[\text{NIS}] \approx 2.0$ on nominal data)
- $S_k \ge 20.0 \implies$ **DEGRADED**
- $S_k \ge 40.0 \implies$ **UNTRUSTED**

### 3. Stream Health & Inter-Arrival Timing
Evaluates GNSS packet inter-arrival times $\Delta t = t_k - t_{k-1}$:
- Nominal period: $\Delta t_{\text{nominal}} \approx 0.2\text{s}$ (5 Hz)
- Jitter threshold: $|\Delta t - \Delta t_{\text{nominal}}| > 8\text{ms} \implies$ **DEGRADED**
- Latency / gap threshold: $\Delta t > 350\text{ms} \implies$ **DEGRADED**
- Out-of-order timestamps ($\Delta t \le 0$) $\implies$ **DEGRADED**

### 4. Convergence Warmup Filter
Optional startup transient suppression ($t < t_0 + \text{warmup\_period\_s}$) to avoid false alarms during initial EKF matrix convergence.

---

## Verification & Performance

Frozen detector performance across all scenarios in `AVAILABLE_SCENARIOS`:
- **100% of injected faults detected** (6/6 fault scenarios flagged with state leaving TRUSTED).
- **0 false alarms** on nominal synthetic flight data.
- **Fast detection delay**: 0.20s for step jumps, 0.24s–0.40s for timing faults, 0.82s for dropouts.
- **Auditable & Deterministic**: Zero black-box neural networks, maps directly into FPGA / hardware stream coprocessors (`docs/hw_sw_partition_v0.md`).

