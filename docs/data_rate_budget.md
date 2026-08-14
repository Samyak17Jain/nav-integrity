# Data Rate Budget

Measured from a 60 second healthy scenario run:

```bash
python experiments/run_scenario.py --scenario healthy
```

Experiment directory:

```text
experiments/2026-08-14_164109_healthy
```

## Scenario

| Field | Value |
| --- | ---: |
| Duration | 60 s |
| IMU period | 0.02 s |
| IMU rate | 50 Hz |
| GNSS period | 0.2 s |
| GNSS rate | 5 Hz |
| Trajectory | constant_velocity |
| Seed | 42 |

## Sample Counts

| Stream | Rows | Effective Rate |
| --- | ---: | ---: |
| Raw truth + IMU (`raw_data.csv`) | 3,000 | 50 Hz |
| GNSS (`gnss_data.csv`) | 300 | 5 Hz |
| Estimate (`estimate.csv`) | 3,000 | 50 Hz |

## File Sizes

| File | Bytes | Approx Bytes/s Over 60 s |
| --- | ---: | ---: |
| `config.json` | 519 | 8.7 |
| `raw_data.csv` | 242,227 | 4,037.1 |
| `gnss_data.csv` | 17,568 | 292.8 |
| `estimate.csv` | 345,939 | 5,765.7 |
| `metrics.json` | 190 | 3.2 |
| `trajectory_plot.png` | 113,559 | 1,892.7 |

The persisted sensor/input CSVs for the healthy case are `raw_data.csv` and
`gnss_data.csv`, totaling 259,795 bytes for 60 seconds, or about 4.33 kB/s.
The full saved experiment directory, including estimates, metrics, config, and
plot, is 720,002 bytes, or about 12.00 kB/s if amortized over the run.
