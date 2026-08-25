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

FIXED HERE (2026-08-25): convert_imu_samples() previously passed
body-frame accel straight through as if it were already world-frame,
matching ekf.py's Week1 simplification ("IMU accel is treated as
already expressed in the world/NED frame" - valid for the synthetic
simulator, which never yaws, but not for real flights). N confirmed
this as the root cause of Week3's ~17x EKF-vs-PX4 disagreement
(docs/px4_comparison.md): a controlled near-zero-yaw log dropped the
disagreement from 866.84cm to 3.56cm (~244x). convert_imu_samples()
now accepts an optional attitude_df (src.px4_adapter.load_attitude_yaw_df)
and rotates body-frame accel into NED using the nearest-in-time yaw,
per docs/coordinate_frames.md's body->navigation rotation convention.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from src.data_io import GnssMeasurement, ImuMeasurement
from src.geodetic import lla_to_local_ne
from src.interfaces import GnssSample, ImuSample

_NS_TO_S = 1e-9
_DEFAULT_YAW_MATCH_TOLERANCE_NS = 20_000_000  # 20ms; attitude publishes ~250Hz (~4ms nominal spacing)


def _match_yaw_rad(
    timestamps_ns: list[int],
    attitude_df: pd.DataFrame,
    tolerance_ns: int = _DEFAULT_YAW_MATCH_TOLERANCE_NS,
) -> np.ndarray:
    """Nearest-in-time match of each IMU timestamp to attitude_df's yaw_rad.

    attitude_df must have `timestamp_ns` (int) and `yaw_rad` (float)
    columns (src.px4_adapter.load_attitude_yaw_df). Order-independent -
    handles unsorted input. Timestamps with nothing in attitude_df within
    tolerance_ns come back as NaN, same convention pandas.merge_asof uses.
    """
    order = np.argsort(timestamps_ns)
    sorted_ts = np.asarray(timestamps_ns, dtype=np.int64)[order]

    merged = pd.merge_asof(
        pd.DataFrame({"timestamp_ns": sorted_ts}),
        attitude_df[["timestamp_ns", "yaw_rad"]].sort_values("timestamp_ns"),
        on="timestamp_ns",
        direction="nearest",
        tolerance=tolerance_ns,
    )

    yaw_rad = np.empty(len(timestamps_ns), dtype=float)
    yaw_rad[order] = merged["yaw_rad"].to_numpy()
    return yaw_rad


def convert_imu_samples(
    samples: list[ImuSample],
    t0_ns: int,
    attitude_df: pd.DataFrame | None = None,
) -> list[ImuMeasurement]:
    """Convert ImuSamples to ImuMeasurements, with `t` relative to t0_ns.

    Drops samples marked invalid (valid=False) rather than passing them
    downstream as if they were normal measurements - consistent with
    docs/sensor_dropout_behavior.md §9's "invalid sample shall not update
    the estimator state" principle, applied here at the earliest point
    it can be applied.

    attitude_df (src.px4_adapter.load_attitude_yaw_df's output), if
    given, rotates each sample's body-frame accel [forward, right] into
    the NED world frame [north, east] using the nearest-in-time yaw -
    required for real PX4 flights with any yaw, since ekf.py assumes
    accel is already world-frame. Samples with no attitude match within
    tolerance are dropped (same "don't feed the estimator a guess"
    reasoning as the valid=False filter above) rather than passed through
    unrotated.

    attitude_df=None keeps the old body==world passthrough - only valid
    when yaw is known to stay ~0 (e.g. the synthetic simulator, which
    never yaws). Passing an attitude_df that turns out to be empty (the
    source log had no vehicle_attitude data at all) raises, since that's
    a real data problem, not a chosen fallback.
    """
    valid_samples = [s for s in samples if s.valid]
    if not valid_samples:
        return []

    yaw_rad = None
    if attitude_df is not None:
        if attitude_df.empty:
            raise ValueError(
                "attitude_df was given but has no rows - can't rotate "
                "body-frame accel into NED without yaw. Pass "
                "attitude_df=None only when body==world is actually a "
                "safe assumption (e.g. synthetic data that never yaws)."
            )
        yaw_rad = _match_yaw_rad([s.timestamp_ns for s in valid_samples], attitude_df)

    measurements = []
    for i, s in enumerate(valid_samples):
        if yaw_rad is not None and math.isnan(yaw_rad[i]):
            continue  # no attitude sample within tolerance - drop rather than guess

        t = (s.timestamp_ns - t0_ns) * _NS_TO_S
        forward, right = s.accel_body_mps2
        if yaw_rad is not None:
            psi = yaw_rad[i]
            ax = math.cos(psi) * forward - math.sin(psi) * right
            ay = math.sin(psi) * forward + math.cos(psi) * right
        else:
            ax, ay = forward, right

        measurements.append(ImuMeasurement(t=t, ax=ax, ay=ay, gz=s.gyro_z_radps))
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
