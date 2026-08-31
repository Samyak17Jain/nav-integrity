import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import math

import pytest

from src.interfaces import GnssSample, ImuSample
from src.px4_adapter import (
    ATTITUDE_TOPIC,
    ESTIMATOR_STATUS_FLAGS_TOPIC,
    GNSS_TOPIC,
    IMU_TOPIC,
    load_attitude_rpy_df,
    load_attitude_yaw_df,
    load_estimator_status_flags_df,
    load_gnss_samples,
    load_imu_samples,
    load_local_position_df,
)


class _FakeDataset:
    """Mimics pyulog's ULog.data_list entries closely enough for the adapter."""

    def __init__(self, name, multi_id, data):
        self.name = name
        self.multi_id = multi_id
        self.data = data


class _FakeULog:
    """Mimics pyulog.ULog closely enough for the adapter (only .data_list is used)."""

    def __init__(self, data_list):
        self.data_list = data_list


def _make_sensor_combined_dataset(instance=0):
    # Two rows, mirroring real field names/shapes seen in docs/px4_measured_topics.md
    data = {
        "timestamp": [6796000, 6800000],
        "gyro_rad[0]": [-4.9e-05, 7.9e-04],
        "gyro_rad[1]": [-1.29e-04, -4.08e-04],
        "gyro_rad[2]": [-1.11e-04, 5.18e-04],
        "accelerometer_m_s2[0]": [-0.0023, -0.0013],
        "accelerometer_m_s2[1]": [-0.0070, -0.0062],
        "accelerometer_m_s2[2]": [-9.8038, -9.8016],
    }
    return _FakeDataset(IMU_TOPIC, instance, data)


def _make_gps_dataset(instance=0):
    data = {
        "timestamp": [6768000, 6800000],
        "latitude_deg": [47.39797097850104, 47.39797094373067],
        "longitude_deg": [8.546163724966707, 8.54616376116803],
        "vel_n_m_s": [-0.0043, -0.0076],
        "vel_e_m_s": [0.0038, 0.0038],
        "fix_type": [3, 3],
        "satellites_used": [10, 10],
        "hdop": [0.7, 0.7],
        "vdop": [1.1, 1.1],
    }
    return _FakeDataset(GNSS_TOPIC, instance, data)


def _make_gps_dataset_legacy_schema(instance=0):
    # Legacy vehicle_gps_position schema: lat/lon as int32, scaled by 1e7,
    # rather than the newer latitude_deg/longitude_deg float fields. Seen in
    # 4 of 5 real public PX4 logs pulled 2026-08-31, including one from
    # 2025-09 - not just an old-firmware quirk.
    data = {
        "timestamp": [6768000, 6800000],
        "lat": [473979709, 473979709],
        "lon": [85461637, 85461637],
        "vel_n_m_s": [-0.0043, -0.0076],
        "vel_e_m_s": [0.0038, 0.0038],
        "fix_type": [3, 3],
        "satellites_used": [10, 10],
        "hdop": [0.7, 0.7],
        "vdop": [1.1, 1.1],
    }
    return _FakeDataset(GNSS_TOPIC, instance, data)


def _make_attitude_dataset(instance=0):
    # Three yaw angles via their quaternions (w, x, y, z), x=y=0 (no
    # roll/pitch): 0deg, +90deg, 180deg, matching
    # docs/coordinate_frames.md's worked examples.
    yaws = [0.0, math.pi / 2, math.pi]
    data = {
        "timestamp": [6796000, 6800000, 6804000],
        "q[0]": [math.cos(y / 2) for y in yaws],
        "q[1]": [0.0, 0.0, 0.0],
        "q[2]": [0.0, 0.0, 0.0],
        "q[3]": [math.sin(y / 2) for y in yaws],
    }
    return _FakeDataset(ATTITUDE_TOPIC, instance, data)


def _quat_from_rpy(roll, pitch, yaw):
    """ZYX-Euler (yaw, then pitch, then roll) -> quaternion (w,x,y,z),
    the inverse of load_attitude_rpy_df's decomposition. Used to build
    fixtures with a known, non-zero roll/pitch/yaw combination."""
    cr, sr = math.cos(roll / 2), math.sin(roll / 2)
    cp, sp = math.cos(pitch / 2), math.sin(pitch / 2)
    cy, sy = math.cos(yaw / 2), math.sin(yaw / 2)
    return (
        cy * cp * cr + sy * sp * sr,
        cy * cp * sr - sy * sp * cr,
        sy * cp * sr + cy * sp * cr,
        sy * cp * cr - cy * sp * sr,
    )


def _make_rpy_dataset(rpy_list, instance=0):
    """rpy_list: list of (roll_rad, pitch_rad, yaw_rad) tuples, one row each."""
    quats = [_quat_from_rpy(*rpy) for rpy in rpy_list]
    data = {
        "timestamp": [6796000 + i * 4000 for i in range(len(rpy_list))],
        "q[0]": [q[0] for q in quats],
        "q[1]": [q[1] for q in quats],
        "q[2]": [q[2] for q in quats],
        "q[3]": [q[3] for q in quats],
    }
    return _FakeDataset(ATTITUDE_TOPIC, instance, data)


def _make_estimator_status_flags_dataset(instance=0):
    data = {
        "timestamp": [1_000_000, 1_020_000, 1_040_000],
        "cs_mag_field_disturbed": [0, 1, 0],
        "cs_inertial_dead_reckoning": [0, 0, 0],
        "fs_bad_acc_clipping": [0, 0, 1],
        "reject_hor_pos": [0, 0, 1],
    }
    return _FakeDataset(ESTIMATOR_STATUS_FLAGS_TOPIC, instance, data)


def test_load_imu_samples_maps_fields_and_converts_timestamp():
    ulog = _FakeULog([_make_sensor_combined_dataset()])

    samples = load_imu_samples(ulog)

    assert len(samples) == 2
    assert all(isinstance(s, ImuSample) for s in samples)

    first = samples[0]
    assert first.timestamp_ns == 6796000 * 1000  # us -> ns
    assert first.accel_body_mps2 == (-0.0023, -0.0070)
    assert first.gyro_z_radps == -1.11e-04
    assert first.source_topic == IMU_TOPIC
    assert first.source_instance == 0
    assert first.sequence == 0
    assert first.valid is True


def test_load_imu_samples_second_row_matches_source():
    ulog = _FakeULog([_make_sensor_combined_dataset()])

    samples = load_imu_samples(ulog)

    second = samples[1]
    assert second.timestamp_ns == 6800000 * 1000
    assert second.accel_body_mps2 == (-0.0013, -0.0062)
    assert second.gyro_z_radps == 5.18e-04
    assert second.sequence == 1


def test_load_gnss_samples_maps_fields_and_converts_timestamp():
    ulog = _FakeULog([_make_gps_dataset()])

    samples = load_gnss_samples(ulog)

    assert len(samples) == 2
    assert all(isinstance(s, GnssSample) for s in samples)

    first = samples[0]
    assert first.timestamp_ns == 6768000 * 1000
    assert first.latitude_deg == 47.39797097850104
    assert first.longitude_deg == 8.546163724966707
    assert first.velocity_ne_mps == (-0.0043, 0.0038)
    assert first.fix_type == 3
    assert first.num_sats == 10
    assert first.hdop == 0.7
    assert first.vdop == 1.1
    assert first.position_ne_m is None  # geodetic conversion is a separate stage
    assert first.source_topic == GNSS_TOPIC


def test_load_gnss_samples_handles_legacy_lat_lon_int32_schema():
    ulog = _FakeULog([_make_gps_dataset_legacy_schema()])

    samples = load_gnss_samples(ulog)

    assert len(samples) == 2
    first = samples[0]
    assert first.latitude_deg == pytest.approx(47.3979709)
    assert first.longitude_deg == pytest.approx(8.5461637)
    assert first.velocity_ne_mps == (-0.0043, 0.0038)
    assert first.fix_type == 3


def test_load_imu_samples_missing_topic_returns_empty_list():
    ulog = _FakeULog([_make_gps_dataset()])  # no IMU topic present

    samples = load_imu_samples(ulog)

    assert samples == []


def test_load_gnss_samples_missing_topic_returns_empty_list():
    ulog = _FakeULog([_make_sensor_combined_dataset()])  # no GNSS topic present

    samples = load_gnss_samples(ulog)

    assert samples == []


def test_load_estimator_status_flags_df_derives_px4_state():
    ulog = _FakeULog([_make_estimator_status_flags_dataset()])

    df = load_estimator_status_flags_df(ulog, t0_ns=1_000_000 * 1000)

    assert df["t"].tolist() == [0.0, 0.02, 0.04]
    assert df["px4_state"].tolist() == ["TRUSTED", "DEGRADED", "UNTRUSTED"]
    assert df["px4_alert"].tolist() == [False, True, True]
    assert df.iloc[1]["px4_active_flags"] == "cs_mag_field_disturbed"
    assert "fs_bad_acc_clipping" in df.iloc[2]["px4_active_flags"]
    assert "reject_hor_pos" in df.iloc[2]["px4_active_flags"]


def test_load_estimator_status_flags_df_missing_topic_returns_empty_df():
    ulog = _FakeULog([_make_sensor_combined_dataset()])

    df = load_estimator_status_flags_df(ulog, t0_ns=0)

    assert df.empty
    assert list(df.columns) == ["t", "px4_state", "px4_alert", "px4_active_flags"]


def test_load_attitude_yaw_df_derives_yaw_from_quaternion():
    ulog = _FakeULog([_make_attitude_dataset()])

    df = load_attitude_yaw_df(ulog)

    assert list(df.columns) == ["timestamp_ns", "yaw_rad"]
    assert len(df) == 3
    assert df["timestamp_ns"].tolist() == [6796000 * 1000, 6800000 * 1000, 6804000 * 1000]
    assert df["yaw_rad"].iloc[0] == pytest.approx(0.0, abs=1e-9)
    assert df["yaw_rad"].iloc[1] == pytest.approx(math.pi / 2, abs=1e-9)
    assert abs(df["yaw_rad"].iloc[2]) == pytest.approx(math.pi, abs=1e-9)  # +-pi, atan2 wraps


def test_load_attitude_rpy_df_recovers_known_angles():
    known = [
        (0.0, 0.0, 0.0),
        (math.radians(20), math.radians(-10), math.radians(45)),
        (math.radians(-30), math.radians(15), math.radians(180)),
    ]
    ulog = _FakeULog([_make_rpy_dataset(known)])

    df = load_attitude_rpy_df(ulog)

    assert list(df.columns) == ["timestamp_ns", "roll_rad", "pitch_rad", "yaw_rad"]
    assert len(df) == 3
    for i, (roll, pitch, yaw) in enumerate(known):
        assert df["roll_rad"].iloc[i] == pytest.approx(roll, abs=1e-9)
        assert df["pitch_rad"].iloc[i] == pytest.approx(pitch, abs=1e-9)
        assert df["yaw_rad"].iloc[i] == pytest.approx(yaw, abs=1e-9)


def test_load_attitude_rpy_df_missing_topic_returns_empty_df():
    ulog = _FakeULog([_make_sensor_combined_dataset()])

    df = load_attitude_rpy_df(ulog)

    assert df.empty
    assert list(df.columns) == ["timestamp_ns", "roll_rad", "pitch_rad", "yaw_rad"]


def test_load_attitude_yaw_df_is_yaw_only_view_of_rpy():
    known = [(math.radians(20), math.radians(-10), math.radians(45))]
    ulog = _FakeULog([_make_rpy_dataset(known)])

    yaw_df = load_attitude_yaw_df(ulog)
    rpy_df = load_attitude_rpy_df(ulog)

    assert list(yaw_df.columns) == ["timestamp_ns", "yaw_rad"]
    assert yaw_df["yaw_rad"].iloc[0] == pytest.approx(rpy_df["yaw_rad"].iloc[0])


def test_load_attitude_yaw_df_missing_topic_returns_empty_df():
    ulog = _FakeULog([_make_sensor_combined_dataset()])  # no attitude topic

    df = load_attitude_yaw_df(ulog)

    assert df.empty
    assert list(df.columns) == ["timestamp_ns", "yaw_rad"]


def test_load_imu_samples_respects_instance_selection():
    ulog = _FakeULog([
        _make_sensor_combined_dataset(instance=0),
        _make_sensor_combined_dataset(instance=1),
    ])

    samples_inst0 = load_imu_samples(ulog, instance=0)
    samples_inst1 = load_imu_samples(ulog, instance=1)

    assert len(samples_inst0) == 2
    assert len(samples_inst1) == 2
    assert samples_inst0[0].source_instance == 0
    assert samples_inst1[0].source_instance == 1


def test_gnss_samples_are_frozen_and_immutable():
    ulog = _FakeULog([_make_gps_dataset()])
    samples = load_gnss_samples(ulog)

    import pytest
    with pytest.raises(Exception):
        samples[0].latitude_deg = 0.0  # frozen dataclass should reject mutation


def _make_local_position_dataset(topic_name, instance=0, with_valid_flag=True):
    data = {
        "timestamp": [1_000_000, 1_020_000, 1_040_000],  # 20ms spacing, us
        "x": [0.0, 1.5, 3.0],
        "y": [0.0, -0.5, -1.0],
    }
    if with_valid_flag:
        data["xy_valid"] = [0, 1, 1]  # first row invalid, like real cold-start PX4 data
    return _FakeDataset(topic_name, instance, data)


def test_load_local_position_df_converts_timestamp_and_filters_invalid():
    ds = _make_local_position_dataset("vehicle_local_position")
    ulog = _FakeULog([ds])

    df = load_local_position_df(ulog, "vehicle_local_position", t0_ns=1_000_000 * 1000)

    # first row (xy_valid=0) dropped by default
    assert len(df) == 2
    assert list(df.columns) == ["t", "x", "y"]
    assert df.iloc[0]["t"] == 0.02  # (1_020_000 - 1_000_000) us -> 0.02s
    assert df.iloc[0]["x"] == 1.5
    assert df.iloc[1]["x"] == 3.0


def test_load_local_position_df_require_valid_false_keeps_all_rows():
    ds = _make_local_position_dataset("vehicle_local_position")
    ulog = _FakeULog([ds])

    df = load_local_position_df(
        ulog, "vehicle_local_position", t0_ns=1_000_000 * 1000, require_valid=False,
    )

    assert len(df) == 3


def test_load_local_position_df_missing_valid_flag_keeps_all_rows():
    # groundtruth-like topic with no xy_valid field at all
    ds = _make_local_position_dataset(
        "vehicle_local_position_groundtruth", with_valid_flag=False,
    )
    ulog = _FakeULog([ds])

    df = load_local_position_df(
        ulog, "vehicle_local_position_groundtruth", t0_ns=1_000_000 * 1000,
    )

    assert len(df) == 3


def test_load_local_position_df_missing_topic_raises():
    ulog = _FakeULog([_make_sensor_combined_dataset()])

    import pytest
    with pytest.raises(ValueError):
        load_local_position_df(ulog, "vehicle_local_position", t0_ns=0)
