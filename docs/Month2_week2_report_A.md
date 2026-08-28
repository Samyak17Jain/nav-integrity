# Person A — Month 2, Week 2 Technical Report
## Comprehensive Benchmark Package & Multi-Fault Evaluation

**Date**: August 28, 2026  
**Author**: Person A (Product Validation & Integrity Monitor Track)  
**Artifacts**: `reports/week2_multi_seed_20_summary.csv`, `reports/week2_multi_seed_20_runs.csv`

---

## 1. Executive Summary

In Week 2 of Month 2, Person A expanded the navigation integrity benchmark from single-seed baseline checks to a **20-seed statistical evaluation package** across **11 scenarios** (7 single-fault scenarios + 4 multi-fault combinations, totaling **220 simulation runs**).

### Key Results
* **Detection Robustness**: **100% detection rate** across all 10 fault scenarios across all 20 seeds.
* **Single-Fault Statistical Repeatability**:
  * Step jump (`gnss_jump_5m`): Mean detection delay **$0.09\text{s}$** ($\pm 0.17\text{s}$).
  * Timing delay (`gnss_delay_200ms`): Mean detection delay **$0.21\text{s}$** ($\pm 0.05\text{s}$), precision **$0.982$**, recall **$0.897$**.
  * Timing jitter (`gnss_timing_jitter_10ms`): Mean detection delay **$0.42\text{s}$** ($\pm 0.33\text{s}$), precision **$0.987$**.
  * Dropouts & Stale Fixes: Instantaneous detection on timeout window expiry at **$0.82\text{s}$** with $0.00\text{s}$ recovery delay upon valid packet arrival.
* **Multi-Fault Behavior**: Compound failures are detected rapidly ($0.18\text{s}-1.60\text{s}$) and highlight realistic filter recovery dynamics.

---

## 2. Comprehensive 20-Seed Benchmark Summary (220 Runs)

| Scenario | Fault Type | Seeds | Detection Rate | Detection Delay Mean (s) | Delay Std (s) | Precision Mean | Recall Mean | Recovery Delay Mean (s) | Pos RMSE Mean (m) |
|---|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| `healthy` | None | 20 | — | — | — | — | — | — | $0.81\text{ m} \pm 0.08$ |
| `gnss_delay_200ms` | Transport Delay | 20 | **1.0** | $0.21\text{ s}$ | $0.05\text{ s}$ | **0.982** | **0.897** | $0.18\text{ s}$ | $0.93\text{ m} \pm 0.11$ |
| `gnss_dropout_5s` | Dropout | 20 | **1.0** | $0.82\text{ s}$ | $0.00\text{ s}$ | **1.000** | **0.833** | $0.00\text{ s}$ | $0.81\text{ m} \pm 0.08$ |
| `gnss_jump_5m` | Step Jump | 20 | **1.0** | $0.09\text{ s}$ | $0.17\text{ s}$ | **0.234** | **0.779** | $2.51\text{ s}$ | $1.02\text{ m} \pm 0.09$ |
| `gnss_stale_fix_10s` | Stale Timing | 20 | **1.0** | $0.82\text{ s}$ | $0.00\text{ s}$ | **1.000** | **0.916** | $0.00\text{ s}$ | $0.81\text{ m} \pm 0.08$ |
| `gnss_timing_jitter_10ms` | Packet Jitter | 20 | **1.0** | $0.42\text{ s}$ | $0.33\text{ s}$ | **0.987** | **0.340** | $0.05\text{ s}$ | $0.81\text{ m} \pm 0.08$ |
| `imu_bias_drift_10s` | Bias Drift | 20 | **1.0** | $6.97\text{ s}$ | $0.50\text{ s}$ | **0.113** | **0.287** | $22.56\text{ s}$ | $2.99\text{ m} \pm 0.16$ |
| **`mf_dropout_and_imu_drift`** | **MF-01: Dropout + Drift** | 20 | **1.0** | $0.82\text{ s}$ | $0.00\text{ s}$ | **0.289** | **0.918** | $22.60\text{ s}$ | $3.02\text{ m} \pm 0.09$ |
| **`mf_jump_and_delay`** | **MF-02: Jump + Delay** | 20 | **1.0** | $0.21\text{ s}$ | $0.06\text{ s}$ | **0.418** | **0.919** | $6.40\text{ s}$ | $2.27\text{ m} \pm 0.12$ |
| **`mf_stale_and_gap`** | **MF-03: Stale + Gaps** | 20 | **1.0** | $1.60\text{ s}$ | $0.41\text{ s}$ | **0.222** | **0.805** | $28.18\text{ s}$ | $13.44\text{ m} \pm 0.79$ |
| **`mf_noise_and_maneuver`** | **MF-04: Noise + Turn** | 20 | **1.0** | $0.18\text{ s}$ | $0.27\text{ s}$ | **0.564** | **0.971** | $7.58\text{ s}$ | $1.10\text{ m} \pm 0.13$ |

---

## 3. Analysis of Multi-Fault Combinations

### 3.1. MF-01: GNSS Dropout + IMU Bias Drift
* **Dynamics**: While GNSS is lost (t=15–25s), the platform dead-reckons exclusively on IMU. The accelerating bias drift corrupts velocity and position integration without feedback corrections.
* **Integrity State**: Instantly trips `LOST` at $t=15.82\text{s}$ (timeout). Once GNSS reacquires at $t=25.0\text{s}$, the accumulated position error produces huge initial innovation residuals, keeping the state `UNTRUSTED` / `DEGRADED` for **$22.60\text{s}$** while the EKF estimates the true bias states.

### 3.2. MF-02: GNSS Step Jump + Stream Delay
* **Dynamics**: A 5-meter position jump arrives with 100–300ms variable latency.
* **Integrity State**: Detected in **$0.21\text{s}$** through combined NIS gating and stream delay bounds. The monitor exhibits high recall (**0.919**) and recovers cleanly within **$6.40\text{s}$**.

### 3.3. MF-03: Stale Fix + Intermittent Sensor Gaps
* **Dynamics**: The receiver freezes coordinates and intermittently drops every other packet.
* **Integrity State**: Produces severe dead-reckoning divergence (mean position RMSE **$13.44\text{m}$**). Detected at **$1.60\text{s}$** via freshness delta violations.

### 3.4. MF-04: 3x Noise Floor Elevation during Turning Maneuver
* **Dynamics**: High centrifugal acceleration coupled with 3x elevated IMU and GNSS vibration noise.
* **Integrity State**: Detected in **$0.18\text{s}$** with **0.971 recall**. Demonstrates that CUSUM and chi-square gating track elevated innovation variance under dynamic flight without losing state continuity.

---

## 4. Deep Dive on Precision and Recall Dynamics

In Week 1 review, Person D correctly flagged that binary "100% detection rate" masks precision/recall trade-offs:
1. **`gnss_jump_5m` (Precision 23.4% / Recall 77.9%)**:
   * *Why low precision?* The jump fault duration is only $1.0\text{s}$, but once injected, the filter requires $2.5\text{s}$ to settle back to nominal covariance and position error. The monitor legitimately flags `DEGRADED` during this $2.5\text{s}$ recovery tail. In binary scoring against the $1.0\text{s}$ ground-truth window, post-fault recovery ticks are scored as "false positives", artificially depressing precision despite being physical behavior.
2. **`gnss_timing_jitter_10ms` (Precision 98.7% / Recall 34.0%)**:
   * *Why low recall?* The 10ms jitter is injected uniformly across a 10s window. Only ticks that cross the $| \Delta t - 0.2\text{s} | > 8\text{ms}$ threshold trip `DEGRADED`. Mild jitter ticks within $[-8\text{ms}, +8\text{ms}]$ remain `TRUSTED`, lowering continuous-time recall while maintaining 98.7% precision on actual timing spikes.

---

## 5. Conclusion & Week 3 Recommendations

1. **Benchmark Package Frozen**: 20-seed runs across all 11 scenarios are fully automated and verified via `scripts/run_multi_seed_benchmark.py`.
2. **Next Steps (Week 3)**:
   * Evaluate customer flight logs against these 11 benchmark profiles.
   * Add reason-code metadata to output telemetry.
   * Address $1\sigma$ uncertainty under-containment identified in Week 1 calibration.
