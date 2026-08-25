import math
import os
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.data_io import GnssMeasurement, ImuMeasurement
from src.interfaces import GnssSample, ImuSample
from src.px4_conversion import (
    common_t0_ns,
    convert_gnss_samples,
    convert_imu_samples,
    gnss_measurements_to_df,
    imu_measurements_to_df,
)


def _quat_from_rpy(roll: float, pitch: float, yaw: float) -> tuple[float, float, float, float]:
    """ZYX-Euler (yaw, then pitch, then roll) -> quaternion (w,x,y,z),
    for building attitude fixtures from angles that are easy to reason
    about by hand."""
    cr, sr = math.cos(roll / 2), math.sin(roll / 2)
    cp, sp = math.cos(pitch / 2), math.sin(pitch / 2)
    cy, sy = math.cos(yaw / 2), math.sin(yaw / 2)
    return (
        cy * cp * cr + sy * sp * sr,
        cy * cp * sr - sy * sp * cr,
        sy * cp * sr + cy * sp * cr,
        sy * cp * cr - cy * sp * sr,
    )


def _attitude_df(rows: list[tuple[int, float, float, float]]) -> pd.DataFrame:
    """rows: list of (timestamp_ns, roll_rad, pitch_rad, yaw_rad)."""
    data = [(ts, *_quat_from_rpy(roll, pitch, yaw)) for ts, roll, pitch, yaw in rows]
    return pd.DataFrame(data, columns=["timestamp_ns", "qw", "qx", "qy", "qz"])


def _imu(ts_ns, ax=0.1, ay=0.2, az=0.0, gz=0.01, valid=True):
    return ImuSample(
        timestamp_ns=ts_ns, accel_body_mps2=(ax, ay), accel_down_mps2=az,
        gyro_z_radps=gz, valid=valid,
    )


def _gnss(ts_ns, lat=47.397, lon=8.546, hdop=0.7, sats=10, valid=True):
    return GnssSample(
        timestamp_ns=ts_ns, latitude_deg=lat, longitude_deg=lon,
        hdop=hdop, num_sats=sats, valid=valid,
    )


def test_convert_imu_samples_relative_time_and_fields():
    t0 = 1_000_000_000  # ns
    samples = [_imu(t0), _imu(t0 + 4_000_000, ax=0.5, ay=-0.3, gz=0.02)]

    result = convert_imu_samples(samples, t0_ns=t0)

    assert len(result) == 2
    assert all(isinstance(m, ImuMeasurement) for m in result)
    assert result[0].t == 0.0
    assert result[1].t == 0.004  # 4ms later
    assert result[1].ax == 0.5
    assert result[1].ay == -0.3
    assert result[1].gz == 0.02


def test_convert_imu_samples_drops_invalid():
    t0 = 0
    samples = [_imu(t0, valid=True), _imu(t0 + 1000, valid=False), _imu(t0 + 2000, valid=True)]

    result = convert_imu_samples(samples, t0_ns=t0)

    assert len(result) == 2


def test_convert_imu_samples_attitude_df_none_keeps_body_passthrough():
    """Default (no attitude given) preserves the pre-fix behavior - body
    frame passed straight through as if it were world frame."""
    t0 = 0
    samples = [_imu(t0, ax=0.01, ay=-0.01)]

    result = convert_imu_samples(samples, t0_ns=t0, attitude_df=None)

    assert result[0].ax == 0.01
    assert result[0].ay == -0.01


def test_convert_imu_samples_rotates_using_matched_yaw_at_90_degrees():
    """docs/coordinate_frames.md's worked example: at yaw=+90deg (level,
    no roll/pitch), body forward maps to navigation East and body right
    maps to navigation South (i.e. north = -right, east = forward).
    Confirms the quaternion rotation reduces to the old yaw-only formula
    when the vehicle is level."""
    t0 = 0
    samples = [_imu(t0, ax=0.01, ay=-0.01)]  # forward=0.01, right=-0.01
    attitude = _attitude_df([(t0, 0.0, 0.0, math.pi / 2)])

    result = convert_imu_samples(samples, t0_ns=t0, attitude_df=attitude)

    assert result[0].ax == pytest.approx(0.01, abs=1e-9)  # north = -right
    assert result[0].ay == pytest.approx(0.01, abs=1e-9)  # east = forward


def test_convert_imu_samples_rotates_using_matched_yaw_at_zero_degrees():
    """At yaw=0, level, rotation is identity: north=forward, east=right."""
    t0 = 0
    samples = [_imu(t0, ax=0.5, ay=-0.3)]
    attitude = _attitude_df([(t0, 0.0, 0.0, 0.0)])

    result = convert_imu_samples(samples, t0_ns=t0, attitude_df=attitude)

    assert result[0].ax == pytest.approx(0.5, abs=1e-9)
    assert result[0].ay == pytest.approx(-0.3, abs=1e-9)


def test_convert_imu_samples_down_accel_contributes_when_pitched():
    """The core new capability (2026-08-25 quaternion-rotation upgrade):
    with nonzero pitch, the down-axis accel - previously dropped
    entirely by the yaw-only rotation - now correctly contributes to
    north/east. Hand-verified against the rotation-matrix formula: at
    pure +90deg pitch (roll=yaw=0), north = down and east = right."""
    t0 = 0
    samples = [_imu(t0, ax=0.01, ay=-0.01, az=-9.81)]
    attitude = _attitude_df([(t0, 0.0, math.pi / 2, 0.0)])

    result = convert_imu_samples(samples, t0_ns=t0, attitude_df=attitude)

    assert result[0].ax == pytest.approx(-9.81, abs=1e-6)  # north = down
    assert result[0].ay == pytest.approx(-0.01, abs=1e-6)  # east = right (unaffected here)


def test_convert_imu_samples_attitude_df_none_ignores_down_accel():
    """The body==world passthrough path (attitude_df=None) never
    consumes accel_down_mps2 - only meaningful once there's an attitude
    to rotate by."""
    t0 = 0
    samples = [_imu(t0, ax=0.01, ay=-0.01, az=-9.81)]

    result = convert_imu_samples(samples, t0_ns=t0, attitude_df=None)

    assert result[0].ax == 0.01
    assert result[0].ay == -0.01


def test_convert_imu_samples_uses_nearest_attitude_within_tolerance():
    t0 = 1_000_000_000
    samples = [_imu(t0)]  # forward=ax default 0.1, right=ay default 0.2
    # nearest attitude sample is 5ms away, well within the 20ms default
    # tolerance - should still match and rotate.
    attitude = _attitude_df([(t0 - 5_000_000, 0.0, 0.0, math.pi / 2), (t0 + 50_000_000, 0.0, 0.0, 0.0)])

    result = convert_imu_samples(samples, t0_ns=t0, attitude_df=attitude)

    assert result[0].ax == pytest.approx(-0.2, abs=1e-9)  # north = -right
    assert result[0].ay == pytest.approx(0.1, abs=1e-9)   # east = forward


def test_convert_imu_samples_drops_samples_with_no_attitude_within_tolerance():
    t0 = 0
    samples = [_imu(t0), _imu(t0 + 1_000_000)]
    # only one attitude sample, 100ms away from both - outside the 20ms
    # default tolerance for both, so both IMU samples should be dropped.
    attitude = _attitude_df([(500_000_000, 0.0, 0.0, 0.0)])

    result = convert_imu_samples(samples, t0_ns=t0, attitude_df=attitude)

    assert result == []


def test_convert_imu_samples_raises_on_empty_attitude_df():
    t0 = 0
    samples = [_imu(t0)]
    empty_attitude = _attitude_df([])

    with pytest.raises(ValueError):
        convert_imu_samples(samples, t0_ns=t0, attitude_df=empty_attitude)


def test_convert_gnss_samples_uses_first_sample_as_origin_by_default():
    t0 = 0
    samples = [_gnss(t0, lat=47.397, lon=8.546), _gnss(t0 + 1_000_000, lat=47.398, lon=8.546)]

    result = convert_gnss_samples(samples, t0_ns=t0)

    assert len(result) == 2
    assert all(isinstance(m, GnssMeasurement) for m in result)
    # first sample is the origin -> (0, 0)
    assert result[0].x == 0.0
    assert result[0].y == 0.0
    # second sample moved north (higher lat) -> positive x, roughly zero y
    assert result[1].x > 0
    assert abs(result[1].y) < 1.0


def test_convert_gnss_samples_respects_explicit_reference():
    t0 = 0
    samples = [_gnss(t0, lat=47.397, lon=8.546)]

    result = convert_gnss_samples(
        samples, t0_ns=t0,
        reference_latitude_deg=47.397, reference_longitude_deg=8.546,
    )

    assert result[0].x == 0.0
    assert result[0].y == 0.0


def test_convert_gnss_samples_maps_quality_fields():
    t0 = 0
    samples = [_gnss(t0, hdop=1.3, sats=8)]

    result = convert_gnss_samples(samples, t0_ns=t0)

    assert result[0].hdop == 1.3
    assert result[0].sat_count == 8


def test_convert_gnss_samples_drops_invalid():
    t0 = 0
    samples = [_gnss(t0, valid=True), _gnss(t0 + 1000, valid=False)]

    result = convert_gnss_samples(samples, t0_ns=t0)

    assert len(result) == 1


def test_convert_gnss_samples_empty_input_returns_empty_list():
    assert convert_gnss_samples([], t0_ns=0) == []


def test_common_t0_ns_picks_earliest_across_both_streams():
    imu = [_imu(5000), _imu(3000)]
    gnss = [_gnss(1000), _gnss(9000)]

    assert common_t0_ns(imu, gnss) == 1000


def test_common_t0_ns_ignores_invalid_samples():
    imu = [_imu(500, valid=False), _imu(3000)]
    gnss = [_gnss(1000)]

    assert common_t0_ns(imu, gnss) == 1000


def test_common_t0_ns_raises_on_no_valid_samples():
    import pytest
    with pytest.raises(ValueError):
        common_t0_ns([], [])


def test_imu_measurements_to_df_has_expected_columns_and_values():
    t0 = 0
    imu_samples = [_imu(t0), _imu(t0 + 4_000_000, ax=0.5, ay=-0.3)]
    measurements = convert_imu_samples(imu_samples, t0_ns=t0)

    df = imu_measurements_to_df(measurements)

    assert list(df.columns) == ["t", "ax", "ay"]
    assert len(df) == 2
    assert df.iloc[0]["t"] == 0.0
    assert df.iloc[1]["ax"] == 0.5
    assert df.iloc[1]["ay"] == -0.3


def test_imu_measurements_to_df_empty_list():
    df = imu_measurements_to_df([])
    assert list(df.columns) == ["t", "ax", "ay"]
    assert len(df) == 0


def test_gnss_measurements_to_df_has_expected_columns_and_values():
    t0 = 0
    gnss_samples = [_gnss(t0, lat=47.397, lon=8.546)]
    measurements = convert_gnss_samples(gnss_samples, t0_ns=t0)

    df = gnss_measurements_to_df(measurements)

    assert list(df.columns) == ["t", "x", "y"]
    assert len(df) == 1
    assert df.iloc[0]["t"] == 0.0
    assert df.iloc[0]["x"] == 0.0
    assert df.iloc[0]["y"] == 0.0


def test_gnss_measurements_to_df_empty_list():
    df = gnss_measurements_to_df([])
    assert list(df.columns) == ["t", "x", "y"]
    assert len(df) == 0
