# Week 3 AIML Initial Summary

Date: August 19, 2026

This note summarizes the current Week 3 AIML status after rerunning all
synthetic scenarios on August 19, 2026 and generating
`reports/week3_aiml_benchmark.csv`.

## Synthetic results

| Scenario | Detected | Detection delay (s) | False alarm |
|---|---:|---:|---:|
| `healthy` | n/a | n/a | no |
| `gnss_dropout_5s` | yes | 0.82 | no |
| `gnss_jump_5m` | yes | 0.20 | no |
| `gnss_stale_fix_10s` | yes | 0.82 | no |
| `imu_bias_drift_10s` | yes | 7.40 | no |
| `gnss_delay_200ms` | no | n/a | no |
| `gnss_timing_jitter_10ms` | no | n/a | no |

## Current interpretation

- The simple rule baseline works well on dropout, jump, and stale-fix cases.
- IMU bias drift is detected, but later than the sharper GNSS faults.
- Healthy remains clean in the current synthetic run set.
- Delay and timing-jitter faults are still missed, matching the roadmap's
  earlier warning that these may need threshold tuning or stronger logic.

## Real-log status

The Week 3 PX4-status comparison code is implemented, but no `.ulg` logs
were found in:

- this repository
- `C:\Users\Videep\Downloads`
- `C:\Users\Videep\OneDrive\Documents`

Until at least one real PX4 ULog is available, the following Week 3 item
remains only partially complete:

- compare detector output against PX4's own estimator status flags

## Next step

Open `experiments/week3_aiml_evaluation.ipynb`, let it auto-discover any
available `.ulg` logs, or add one manually, then rerun the real-log replay
section to populate:

- `px4_estimator_status.csv`
- `detector_vs_px4_status.csv`
- PX4-vs-detector agreement metrics in `metrics.json`
