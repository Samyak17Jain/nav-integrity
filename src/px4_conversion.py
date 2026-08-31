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
disagreement from 866.84cm to 3.56cm (~244x).

UPDATED (2026-08-25, same day): a first attempt rotated by yaw alone
(Euler angle from the quaternion). N reran the original full-yaw
`run_01.ulg` with that fix and disagreement did NOT improve - 866.84cm
-> 889.32cm RMSE, max error up ~43%. Root cause: yaw-only rotation
ignores roll/pitch, and `sensor_combined`'s accel is raw,
gravity-included specific force (docs/px4_raw_vs_fused.md) - gravity
only stays off the body forward/right axes when the vehicle is level.
D's diagnostic (scripts/correlate_disagreement_with_attitude.py)
confirmed disagreement correlates much more with |roll|/|pitch|
(0.57/0.62) than |yaw| (0.12) on `run_01.ulg`, where pitch reached
~87deg - close enough to the +-90deg gimbal-lock singularity that
Euler angles are a bad basis for the rotation itself (a yaw
cross-check against PX4's own heading agreed to 0.26deg on average but
was off by up to 139deg at the extremes, consistent with gimbal-lock
instability).

convert_imu_samples() now rotates using the raw quaternion directly
(src.px4_adapter.load_attitude_quaternion_df) via the standard
quaternion-to-rotation-matrix formula - no trigonometry, no Euler
angles, no gimbal-lock singularity. This needs all three body-frame
accel components, which is why ImuSample gained accel_down_mps2
(interfaces.py, same day). Gravity compensation is NOT applied here -
ruled out by construction, not just deferred: NED's down axis is
defined as the local vertical, so gravity has zero north/east
component in NED regardless of attitude. Given an exact rotation (as
implemented here), adding or subtracting gravity before/after
rotating cannot change the north/east output the 2D EKF consumes -
only the down component, which nothing downstream reads. (Team
verified this reasoning 2026-08-25 before deciding NOT to implement
gravity compensation.)

UPDATE (2026-08-25, stage 3 result): N reran run_01.ulg with this
quaternion rotation - EKF-vs-PX4 RMSE 866.84cm (original) / 889.32cm
(yaw-only) -> 627.27cm (-27.6%). Real improvement, but still >12x
PX4's own 50.13cm error floor - a meaningful gap remains. Team
decision: investigate attitude/IMU timestamp matching/staleness next,
not gravity compensation (see above) and not ekf.py changes.

UPDATE (2026-08-25, stage 4): _match_quaternion() (nearest-in-time,
one sample) replaced with _interpolate_quaternion() (SLERP between the
two bracketing attitude samples). Nearest-match can be up to ~half the
attitude publish interval stale (~2ms typical at the measured ~250Hz
rate, docs/px4_topic_mapping.md); during the fast rotation segments of
run_01.ulg (full yaw range, pitch to ~87deg), that staleness could
translate into real rotation error at exactly the moments that matter
most. SLERP gives the mathematically correct interpolated attitude
between samples instead of snapping to whichever one happens to be
closer. Not yet verified against run_01.ulg - same real-log
availability limitation as every fix in this file's history.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from src.data_io import GnssMeasurement, ImuMeasurement
from src.geodetic import lla_to_local_ne
from src.interfaces import GnssSample, ImuSample

_NS_TO_S = 1e-9
_DEFAULT_ATTITUDE_MATCH_TOLERANCE_NS = 20_000_000  # 20ms; attitude publishes ~250Hz (~4ms nominal spacing)
_QUATERNION_COLUMNS = ["timestamp_ns", "qw", "qx", "qy", "qz"]
_SLERP_LINEAR_THRESHOLD = 0.9995  # dot product above which slerp falls back to lerp+normalize

# The bracket match in _interpolate_quaternion requires BOTH neighboring
# attitude samples to independently fall within tolerance_ns - so full
# coverage of a normal-cadence gap needs tolerance_ns >= the gap itself,
# not just half of it (worst case is the interval's midpoint, where each
# side is exactly half the gap). _DEFAULT_ATTITUDE_MATCH_TOLERANCE_NS
# alone assumes ~4ms spacing (SITL-typical); confirmed 2026-08-31 (Person
# D) against 5 real public PX4 logs that 4 of 5 publish vehicle_attitude
# at only ~20-31Hz (32-50ms spacing) - with the fixed 20ms tolerance, the
# two-sided condition becomes mathematically unsatisfiable for >99.9% of
# samples on those logs (measured directly), silently collapsing a
# multi-thousand-row real flight down to single-digit usable rows with no
# error raised. _resolve_attitude_match_tolerance_ns adapts the tolerance
# to the attitude stream's own measured spacing when there's enough data
# to trust the measurement (below _MIN_ATTITUDE_SAMPLES_FOR_ADAPTIVE_TOLERANCE
# it's just as likely to be measuring a test fixture's one deliberate gap
# as a real cadence, so it falls back to the fixed default instead).
_MIN_ATTITUDE_SAMPLES_FOR_ADAPTIVE_TOLERANCE = 10
_ADAPTIVE_TOLERANCE_SPACING_MULTIPLIER = 1.5  # margin above median for normal publish jitter


def _slerp(q0: np.ndarray, q1: np.ndarray, frac: float) -> np.ndarray:
    """Spherical linear interpolation between two unit quaternions
    (w,x,y,z arrays), frac in [0, 1]. Takes the shorter of the two
    paths between q0/q1 (a quaternion and its negation represent the
    same rotation). Falls back to linear interpolation + renormalize
    when the quaternions are nearly identical, avoiding a
    division-by-near-zero in the general formula.
    """
    dot = float(np.dot(q0, q1))
    if dot < 0.0:
        q1 = -q1
        dot = -dot
    dot = min(dot, 1.0)

    if dot > _SLERP_LINEAR_THRESHOLD:
        result = q0 + frac * (q1 - q0)
        return result / np.linalg.norm(result)

    theta_0 = math.acos(dot)
    theta = theta_0 * frac
    q_perp = q1 - q0 * dot
    q_perp = q_perp / np.linalg.norm(q_perp)
    return q0 * math.cos(theta) + q_perp * math.sin(theta)


def _resolve_attitude_match_tolerance_ns(attitude_df: pd.DataFrame) -> int:
    """Derive the attitude bracket-match tolerance from the stream's own
    measured sample spacing (median), so it adapts to whatever rate the
    source actually publishes at instead of assuming SITL-typical ~4ms
    spacing. Falls back to _DEFAULT_ATTITUDE_MATCH_TOLERANCE_NS when
    there are too few samples to trust a measured median (a 2-3 sample
    test fixture's one deliberate gap isn't a cadence measurement) - see
    _MIN_ATTITUDE_SAMPLES_FOR_ADAPTIVE_TOLERANCE.
    """
    if len(attitude_df) < _MIN_ATTITUDE_SAMPLES_FOR_ADAPTIVE_TOLERANCE:
        return _DEFAULT_ATTITUDE_MATCH_TOLERANCE_NS
    sorted_ts = np.sort(attitude_df["timestamp_ns"].to_numpy())
    median_spacing_ns = float(np.median(np.diff(sorted_ts)))
    return int(max(
        _DEFAULT_ATTITUDE_MATCH_TOLERANCE_NS,
        median_spacing_ns * _ADAPTIVE_TOLERANCE_SPACING_MULTIPLIER,
    ))


def _interpolate_quaternion(
    timestamps_ns: list[int],
    attitude_df: pd.DataFrame,
    tolerance_ns: int | None = None,
) -> np.ndarray:
    """SLERP-interpolate attitude_df's quaternion (qw, qx, qy, qz) onto
    each IMU timestamp, using the two bracketing attitude samples
    rather than snapping to whichever one is nearest.

    attitude_df must have the columns in _QUATERNION_COLUMNS
    (src.px4_adapter.load_attitude_quaternion_df). Order-independent -
    handles unsorted input. Falls back to the single nearest sample
    when the IMU timestamp is outside the attitude stream's range (no
    right or no left bracket). A timestamp is dropped (NaN row, same
    convention as pandas.merge_asof) when either bracket - or the
    single nearest sample at the range's edge - is farther than
    tolerance_ns away, rather than interpolating across (or matching
    across) a real gap in the attitude stream.

    tolerance_ns=None (default) resolves via
    _resolve_attitude_match_tolerance_ns - pass an explicit value only
    to override that measurement (e.g. in a test exercising the
    tolerance boundary directly).
    """
    if tolerance_ns is None:
        tolerance_ns = _resolve_attitude_match_tolerance_ns(attitude_df)

    att_ts_sorted_order = np.argsort(attitude_df["timestamp_ns"].to_numpy())
    att_ts = attitude_df["timestamp_ns"].to_numpy()[att_ts_sorted_order]
    att_q = attitude_df[["qw", "qx", "qy", "qz"]].to_numpy()[att_ts_sorted_order]
    n_att = len(att_ts)

    timestamps_ns = np.asarray(timestamps_ns, dtype=np.int64)
    right_idx = np.searchsorted(att_ts, timestamps_ns, side="left")

    result = np.full((len(timestamps_ns), 4), np.nan, dtype=float)
    for i, (t, ridx) in enumerate(zip(timestamps_ns, right_idx)):
        if ridx < n_att and att_ts[ridx] == t:
            result[i] = att_q[ridx]
            continue
        if ridx <= 0:
            if n_att > 0 and (att_ts[0] - t) <= tolerance_ns:
                result[i] = att_q[0]
            continue
        if ridx >= n_att:
            if (t - att_ts[-1]) <= tolerance_ns:
                result[i] = att_q[-1]
            continue

        left_ts, right_ts = att_ts[ridx - 1], att_ts[ridx]
        if (t - left_ts) > tolerance_ns or (right_ts - t) > tolerance_ns:
            continue  # a real gap on at least one side - don't interpolate across it

        frac = (t - left_ts) / (right_ts - left_ts)
        result[i] = _slerp(att_q[ridx - 1], att_q[ridx], frac)

    return result


def _rotate_body_to_ned_horizontal(
    forward: float, right: float, down: float, qw: float, qx: float, qy: float, qz: float,
) -> tuple[float, float]:
    """Rotate a body-frame (FRD) vector into NED using the body->nav
    quaternion, returning only the horizontal (north, east) components -
    the vertical (down) component of the rotated vector isn't needed
    since the EKF stays 2D.

    Standard quaternion-to-rotation-matrix formula (first two rows only,
    since that's all that's consumed): no trigonometry, so no Euler
    gimbal-lock singularity at pitch=+-90deg. Reduces to the earlier
    yaw-only rotation exactly when qx=qy=0 (pure yaw) - see
    tests/test_px4_conversion.py for that equivalence check.
    """
    north = (
        (1.0 - 2.0 * (qy**2 + qz**2)) * forward
        + 2.0 * (qx * qy - qw * qz) * right
        + 2.0 * (qx * qz + qw * qy) * down
    )
    east = (
        2.0 * (qx * qy + qw * qz) * forward
        + (1.0 - 2.0 * (qx**2 + qz**2)) * right
        + 2.0 * (qy * qz - qw * qx) * down
    )
    return north, east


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

    attitude_df (src.px4_adapter.load_attitude_quaternion_df's output),
    if given, rotates each sample's body-frame accel
    [forward, right, down] into the NED world frame [north, east] using
    the SLERP-interpolated quaternion at that exact timestamp (not just
    the nearest attitude sample - see _interpolate_quaternion) -
    required for real PX4 flights with any roll/pitch/yaw, since
    ekf.py assumes accel is already world-frame. No gravity
    compensation is applied (see this module's docstring - ruled out by
    construction, not just deferred). Samples with no attitude
    coverage within tolerance are dropped (same "don't feed the
    estimator a guess" reasoning as the valid=False filter above)
    rather than passed through unrotated.

    attitude_df=None keeps the old body==world passthrough (down is
    ignored entirely in this path) - only valid when attitude is known
    to stay ~level with no yaw (e.g. the synthetic simulator, which
    never rotates). Passing an attitude_df that turns out to be empty
    (the source log had no vehicle_attitude data at all) raises, since
    that's a real data problem, not a chosen fallback.
    """
    valid_samples = [s for s in samples if s.valid]
    if not valid_samples:
        return []

    quaternion = None
    if attitude_df is not None:
        if attitude_df.empty:
            raise ValueError(
                "attitude_df was given but has no rows - can't rotate "
                "body-frame accel into NED without attitude. Pass "
                "attitude_df=None only when body==world is actually a "
                "safe assumption (e.g. synthetic data that never rotates)."
            )
        quaternion = _interpolate_quaternion([s.timestamp_ns for s in valid_samples], attitude_df)

    measurements = []
    for i, s in enumerate(valid_samples):
        if quaternion is not None and np.isnan(quaternion[i]).any():
            continue  # no attitude sample within tolerance - drop rather than guess

        t = (s.timestamp_ns - t0_ns) * _NS_TO_S
        forward, right = s.accel_body_mps2
        if quaternion is not None:
            qw, qx, qy, qz = quaternion[i]
            ax, ay = _rotate_body_to_ned_horizontal(forward, right, s.accel_down_mps2, qw, qx, qy, qz)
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
