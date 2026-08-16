## Confirmed estimator interface

### Function

```python
run_estimator(
    imu_df,
    gnss_df,
    dt,
    accel_noise_std=0.05,
    gnss_noise_std=1.5,
    bias_noise_std=0.01,
) -> estimate_df
```

### IMU input

Required columns:

| Column | Type | Unit | Frame | Meaning |
|---|---|---|---|---|
| `t` | float | seconds | monotonic timeline | Sample time |
| `ax` | float | m/s² | body frame | Body-X acceleration |
| `ay` | float | m/s² | body frame | Body-Y acceleration |

The current estimator does not use `gz`. `gz` remains reserved for a
future orientation upgrade.

### GNSS input

Required columns:

| Column | Type | Unit | Frame | Meaning |
|---|---|---|---|---|
| `t` | float | seconds | monotonic timeline | GNSS measurement time |
| `x` | float | metres | NED | North position |
| `y` | float | metres | NED | East position |

Optional schema fields:

- `valid`.
- `hdop`.
- `sat_count`.

These fields exist but are not currently used by the estimator.

### Timestamp alignment

GNSS timestamps must match the corresponding IMU timeline at rows where
a GNSS fix exists.

The adapter shall not silently shift GNSS timestamps to make them match.
Any interpolation, nearest-row matching, or tolerance policy shall be
documented and tested.

### Fixed timestep

`dt` is a scalar float representing the fixed IMU timestep in seconds.

The current estimator assumes a fixed IMU timestep. Variable timing,
dropouts, and timestamp gaps are not yet fully represented by the
estimator input contract.

### Output

The estimator returns one output row for every IMU row.

Required output columns:

| Column | Meaning |
|---|---|
| `t` | Timestamp copied from the IMU timeline |
| `est_x` | Estimated North position |
| `est_y` | Estimated East position |
| `est_vx` | Estimated North velocity |
| `est_vy` | Estimated East velocity |
| `est_bax` | Estimated X acceleration bias |
| `est_bay` | Estimated Y acceleration bias |
| `cov_trace` | Scalar uncertainty summary |
| `innovation_norm` | NIS at GNSS-update rows; NaN otherwise |
| `state` | Currently `"TRUSTED"` placeholder |
| `reason` | Currently empty-string placeholder |

### Current limitations

- `gz` is not used.
- Orientation is not estimated.
- Body-frame acceleration is consumed directly by the current estimator.
- GNSS quality fields are not used.
- Fault gating is not implemented.
- `state` and `reason` are placeholders.
- The estimator assumes a fixed `dt`.
- Timing gaps and variable-rate IMU data require an integration policy.