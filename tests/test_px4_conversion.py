import os
import sys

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


def _imu(ts_ns, ax=0.1, ay=0.2, gz=0.01, valid=True):
    return ImuSample(
        timestamp_ns=ts_ns, accel_body_mps2=(ax, ay), gyro_z_radps=gz, valid=valid,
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
