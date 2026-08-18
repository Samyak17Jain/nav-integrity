"""
Stage 2 conversion: interfaces.py (ImuSample/GnssSample) -> data_io.py
(ImuMeasurement/GnssMeasurement).

This is the second of two conversion stages (see interfaces.py's module
docstring):

    PX4 ULog
        -> [src/px4_adapter.py, stage 1] ->
    ImuSample / GnssSample          (source-facing, interfaces.py)
        -> [this module, stage 2] ->
    ImuMeasurement / GnssMeasurement (pipeline-facing, data_io.py)
        -> existing ekf.py / runner.py / benchmark.py, unchanged

This stage does two things stage 1 deliberately does not:
  1. Converts absolute nanosecond timestamps into relative float seconds
     (data_io.py's `t` field), anchored to a single t0 shared by both
     streams so IMU and GNSS stay on a common timeline.
  2. Performs the lat/lon -> local north/east geodetic conversion
     (src/geodetic.py), using the first valid GNSS sample as the
     reference origin per docs/coordinate_frames.md §9's requirement
     that the origin be recorded explicitly and not change mid-run.

KNOWN LIMITATION, MEASURED (not fixed here - estimator territory, flagged
for Person N): ekf.py's run_estimator() currently matches GNSS updates to
IMU rows via an exact-match lookup keyed on rounded `t`. Checked against
the real 07_18_49.ulg log (scripts/check_real_conversion.py): 9,674 of
9,905 GNSS timestamps (97.7%) DO exactly match an IMU timestamp after
conversion, likely because PX4's GNSS publication is scheduled on the
same tick as an IMU sample in SITL. The remaining 2.3% (231 samples)
would silently NOT trigger a GNSS update in the current run_estimator()
- no error, just a missed correction. Whether that gap rate is
acceptable, needs a nearest-timestamp fallback, or needs proper
interpolation is Person N's call, not resolved here.
"""

from __future__ import annotations

import pandas as pd

from src.data_io import GnssMeasurement, ImuMeasurement
from src.geodetic import lla_to_local_ne
from src.interfaces import GnssSample, ImuSample

_NS_TO_S = 1e-9


def convert_imu_samples(samples: list[ImuSample], t0_ns: int) -> list[ImuMeasurement]:
    """Convert ImuSamples to ImuMeasurements, with `t` relative to t0_ns.

    Drops samples marked invalid (valid=False) rather than passing them
    downstream as if they were normal measurements - consistent with
    docs/sensor_dropout_behavior.md §9's "invalid sample shall not update
    the estimator state" principle, applied here at the earliest point
    it can be applied.
    """
    measurements = []
    for s in samples:
        if not s.valid:
            continue
        t = (s.timestamp_ns - t0_ns) * _NS_TO_S
        measurements.append(
            ImuMeasurement(
                t=t,
                ax=s.accel_body_mps2[0],
                ay=s.accel_body_mps2[1],
                gz=s.gyro_z_radps,
            )
        )
    return measurements


def convert_gnss_samples(
    samples: list[GnssSample],
    t0_ns: int,
    reference_latitude_deg: float | None = None,
    reference_longitude_deg: float | None = None,
) -> list[GnssMeasurement]:
    """Convert GnssSamples to GnssMeasurements, with `t` relative to t0_ns
    and lat/lon converted to local north/east metres.

    If reference_latitude_deg/reference_longitude_deg are not given, the
    first valid sample's position is used as the origin (north=0,
    east=0 at that point), per docs/coordinate_frames.md §2's proposed
    origin convention. The chosen origin is fixed for the whole call -
    it does not silently drift sample to sample.
    """
    valid_samples = [s for s in samples if s.valid]
    if not valid_samples:
        return []

    if reference_latitude_deg is None or reference_longitude_deg is None:
        reference_latitude_deg = valid_samples[0].latitude_deg
        reference_longitude_deg = valid_samples[0].longitude_deg

    measurements = []
    for s in valid_samples:
        t = (s.timestamp_ns - t0_ns) * _NS_TO_S
        north_m, east_m = lla_to_local_ne(
            s.latitude_deg, s.longitude_deg,
            reference_latitude_deg, reference_longitude_deg,
        )
        measurements.append(
            GnssMeasurement(
                t=t,
                x=north_m,
                y=east_m,
                valid=True,
                hdop=s.hdop if s.hdop is not None else 1.0,
                sat_count=s.num_sats,
            )
        )
    return measurements


def common_t0_ns(imu_samples: list[ImuSample], gnss_samples: list[GnssSample]) -> int:
    """Pick a single t0 (earliest timestamp across both streams) so IMU
    and GNSS measurements share one relative-time origin after
    conversion. Required before calling convert_imu_samples/
    convert_gnss_samples for a matched pair of streams from the same log.
    """
    timestamps = [s.timestamp_ns for s in imu_samples if s.valid] + \
                 [s.timestamp_ns for s in gnss_samples if s.valid]
    if not timestamps:
        raise ValueError("No valid samples in either stream - cannot determine t0")
    return min(timestamps)


def imu_measurements_to_df(measurements: list[ImuMeasurement]) -> pd.DataFrame:
    """Convert a list of ImuMeasurement into the DataFrame shape
    ekf.run_estimator() expects (columns: t, ax, ay)."""
    return pd.DataFrame({
        "t": [m.t for m in measurements],
        "ax": [m.ax for m in measurements],
        "ay": [m.ay for m in measurements],
    })


def gnss_measurements_to_df(measurements: list[GnssMeasurement]) -> pd.DataFrame:
    """Convert a list of GnssMeasurement into the DataFrame shape
    ekf.run_estimator() expects (columns: t, x, y)."""
    return pd.DataFrame({
        "t": [m.t for m in measurements],
        "x": [m.x for m in measurements],
        "y": [m.y for m in measurements],
    })
