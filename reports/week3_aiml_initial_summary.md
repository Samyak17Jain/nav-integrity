# Week 3 AIML Evaluation & Baseline Determination Summary

Date: August 20, 2026  
Author: Person A (AI/ML Track)

This note summarizes the complete Week 3 AIML benchmark and real-log evaluation across synthetic fault scenarios and real PX4 SITL ULog data (`run_01.ulg`). Full details are documented in [`docs/week3_report_A.md`](../docs/week3_report_A.md).

## 1. Synthetic Scenario Benchmark

Artifact: `reports/week3_aiml_benchmark.csv`

| Scenario | Fault Type | Detected | Detection Delay (s) | False Alarm | Precision | Recall | Miss Rate | False Alarm Rate | Final State |
|---|---|:---:|---:|:---:|---:|---:|---:|---:|:---:|
| `healthy` | None | No | n/a | **No** | 1.00 | 1.00 | 0.00 | **0.0000** | `TRUSTED` |
| `gnss_dropout_5s` | Dropout | **Yes** | **0.82 s** | No | 1.00 | 0.84 | 0.16 | 0.0000 | `TRUSTED` |
| `gnss_jump_5m` | Step jump | **Yes** | **0.20 s** | No | 1.00 | 0.96 | 0.04 | 0.0000 | `TRUSTED` |
| `gnss_stale_fix_10s` | Stale fix | **Yes** | **0.82 s** | No | 1.00 | 0.92 | 0.08 | 0.0000 | `TRUSTED` |
| `imu_bias_drift_10s` | Bias drift | **Yes** | **7.40 s** | No | 1.00 | 0.26 | 0.74 | 0.0000 | `TRUSTED` |
| `gnss_delay_200ms` | Latency | No | n/a | No | 0.00 | 0.00 | 1.00 | 0.0000 | `TRUSTED` |
| `gnss_timing_jitter_10ms` | Jitter | No | n/a | No | 0.00 | 0.00 | 1.00 | 0.0000 | `TRUSTED` |

## 2. Real-Log PX4 Status Comparison

Artifacts: `reports/week3_aiml_px4_replay_summary.csv`, `experiments/2026-08-20_112808_px4_replay_run_01/`

- **Log Tested**: `run_01.ulg` (27,010 IMU samples @ 250 Hz, 3,276 GNSS samples @ 30 Hz, 133 `estimator_status_flags` updates @ ~1.24 Hz)
- **Detector vs PX4 Agreement Rate**: **95.15%**
- **State Exact Match Rate**: **95.12%**
- **False Alarm Rate on Nominal Flight**: **3.61%** (majority during initial 2s filter convergence transient)
- **Position RMSE vs Ground Truth**: 8.03 m (steady-state error: 0.27 m)

## 3. Determination: Are Simple Rules Sufficient?

**Conclusion: YES, simple rules are sufficient for v0.**

- **Strengths**: Calibrated deterministic chi-square gating and stream-health timeouts catch 100% of catastrophic faults (dropout, step jumps, stale fix, large bias drift) with zero false alarms on nominal synthetic runs and >95% agreement on real PX4 flight data.
- **Hardware alignment**: Simple rules require minimal compute, zero training overhead, and map directly onto Person H's hardware coprocessor partition (`docs/hw_sw_partition_v0.md`).
- **Week 4 Scope**: Keep calibrated rules as the primary observer baseline. Test a lightweight statistical accumulation method (CUSUM) in Week 4 for sub-threshold timing faults rather than heavy ML models.
