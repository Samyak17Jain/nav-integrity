# Diagnostic Analysis of Pre-Fault False Alarms (Seeds 61 & 45)

**Prepared by:** Person N (Estimator Lead)  
**Date:** 2026-08-28  
**Topic:** Investigation of the 5% (1/20) pre-fault false-alarm rate identified in Person A's Week 2 benchmark runs.

---

## 1. Background & Findings

During the Month 2 Week 2 evaluation of the 20-seed benchmark package (`scripts/run_multi_seed_benchmark.py`), a uniform **5% (1/20) false-alarm rate** was observed across 10 of the 11 evaluation scenarios. This was traced to **seed 61** (and **seed 45** for the turning-trajectory scenario `mf_noise_and_maneuver`), where a non-`TRUSTED` state was briefly triggered before the fault onset at $t=15\text{ s}$.

Diagnostic execution of the `healthy` scenario under seed 61 reveals exactly two anomalous ticks:
1.  **$t = 0.2\text{ s}$**: `innovation_norm` = **$16.05$** $\rightarrow$ transitions to `DEGRADED`
2.  **$t = 45.0\text{ s}$**: `innovation_norm` = **$16.68$** $\rightarrow$ transitions to `DEGRADED`

---

## 2. Root Cause Analysis

### 2.1. Startup Transient ($t = 0.2\text{ s}$)
*   **Mechanism**: The EKF is initialized at $t=0.0\text{s}$ with zero velocity and high initial uncertainty. The very first GNSS correction update occurs at $t=0.2\text{s}$.
*   **Analysis**: Under seed 61, the random noise realization on the first GNSS measurement is slightly larger than average. Because the filter's covariance matrix is still converging, this initial offset produces a high Normalized Innovation Squared (NIS) value of $16.05$, crossing the `DEGRADED_INNOVATION_THRESHOLD = 15.0`.
*   **Remedy**: This is a standard convergence transient. It should be suppressed by enforcing a startup warmup period (e.g., `warmup_period_s = 2.0`) during which the monitor maintains `TRUSTED` state regardless of NIS updates.

### 2.2. Instantaneous Chi-Square Fluctuation ($t = 45.0\text{ s}$)
*   **Mechanism**: In our 2D EKF, the position update is 2-dimensional ($x, y$). Under the null hypothesis of healthy Gaussian noise, the NIS follows a Chi-square distribution with 2 degrees of freedom ($\chi^2_2$).
*   **Analysis**: The probability of a $\chi^2_2$ random variable exceeding the threshold $15.0$ in any single update is:
    $$P(\text{NIS} \ge 15.0) = e^{-15/2} = e^{-7.5} \approx 0.00055 \quad (0.055\%)$$
    In a 60-second flight at 5 Hz, there are 300 updates. The probability that *at least one* update crosses 15.0 by pure random chance is:
    $$P(\text{false alarm over run}) = 1 - (1 - 0.00055)^{300} \approx 15.2\%$$
*   **Scale**: Across the 20 seeds of the benchmark (6,000 updates total), we expect roughly $6,000 \times 0.00055 \approx 3.3$ false alarms. The excursion at $t=45.0\text{ s}$ is a mathematically expected random fluctuation. It is not an EKF model or software bug.

---

## 3. Recommended Actions for Week 3 Integration

To resolve the 5% false alarm rate in our benchmark report card and ensure stable production monitoring, we recommend Person A implement two modifications to the integrity monitor:

1.  **Enforce Startup Warmup**: Pass a default `warmup_s = 2.0` (or `5.0`) to `apply_monitor_state()` in the benchmark suite. This completely eliminates the $t=0.2\text{ s}$ convergence spike.
2.  **Add an M-of-N Consecutive Window**: Do not transition the state to `DEGRADED` instantly on a single tick violation. Instead, require the threshold to be violated for **$M$ consecutive updates** (e.g., 2 or 3 updates in a row). 
    *   *Why?* The probability of two consecutive independent noise updates crossing $15.0$ by chance is $(0.00055)^2 \approx 3 \times 10^{-7}$, dropping the false alarm rate to zero while maintaining sub-second latency for genuine, persistent sensor faults.
