"""Tests for src.runner.run_experiment_from_ulog ("Replay from ULog").

Uses the same fake ULog/dataset stub pattern as test_px4_adapter.py so
these tests run without a real .ulg file or pyulog's parser - only
pyulog.ULog's constructor is bypassed (we hand run_experiment_from_ulog
a fake object with a .data_list, matching what ULog(path) would expose).
"""
import math
import os
import shutil
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.px4_adapter import ATTITUDE_TOPIC, ESTIMATOR_STATUS_FLAGS_TOPIC, GNSS_TOPIC, IMU_TOPIC
from src.runner import run_experiment_from_ulog


class _FakeDataset:
    def __init__(self, name, multi_id, data):
        self.name = name
        self.multi_id = multi_id
        self.data = data


class _FakeULog:
    def __init__(self, data_list):
        self.data_list = data_list


# --- fixture data: a short, near-stationary "hover" run --------------------
#
# IMU @ 50Hz, GNSS @ 5Hz, groundtruth @ 50Hz, all starting at the same
# timestamp and near-zero motion. This isn't meant to exercise EKF
# dynamics (that's ekf.py's job) - it's meant to prove the ULog -> stage1
# -> stage2 -> estimator -> ground-truth-comparison -> saved-artifact
# chain wires together correctly end to end.

_T0_US = 1_000_000
_N_IMU = 100  # 2s @ 50Hz
_N_GNSS = 10  # 2s @ 5Hz
_LAT0, _LON0 = 47.397742, 8.545594


def _make_imu_dataset():
    data = {
        "timestamp": [_T0_US + i * 20_000 for i in range(_N_IMU)],
        "gyro_rad[0]": [0.0] * _N_IMU,
        "gyro_rad[1]": [0.0] * _N_IMU,
        "gyro_rad[2]": [0.0] * _N_IMU,
        "accelerometer_m_s2[0]": [0.01] * _N_IMU,
        "accelerometer_m_s2[1]": [-0.01] * _N_IMU,
        "accelerometer_m_s2[2]": [-9.81] * _N_IMU,
    }
    return _FakeDataset(IMU_TOPIC, 0, data)


def _make_gnss_dataset():
    data = {
        "timestamp": [_T0_US + i * 200_000 for i in range(_N_GNSS)],
        "latitude_deg": [_LAT0] * _N_GNSS,
        "longitude_deg": [_LON0] * _N_GNSS,
        "vel_n_m_s": [0.0] * _N_GNSS,
        "vel_e_m_s": [0.0] * _N_GNSS,
        "fix_type": [3] * _N_GNSS,
        "satellites_used": [10] * _N_GNSS,
        "hdop": [0.7] * _N_GNSS,
        "vdop": [1.1] * _N_GNSS,
    }
    return _FakeDataset(GNSS_TOPIC, 0, data)


def _make_groundtruth_dataset(topic="vehicle_local_position_groundtruth", xy_valid=None):
    # xy_valid=None (default): field absent entirely, matching real
    # groundtruth in the earliest logs checked (see test_px4_adapter's
    # test_load_local_position_df_missing_valid_flag_keeps_all_rows).
    # xy_valid=[...]: explicit per-sample flag, for reproducing the
    # all-zero case actually observed on two separate real PX4/Gazebo
    # logs (see run_experiment_from_ulog's reference_require_valid
    # docstring) - the field IS present in that schema but never 1.
    data = {
        "timestamp": [_T0_US + i * 20_000 for i in range(_N_IMU)],
        "x": [0.0] * _N_IMU,
        "y": [0.0] * _N_IMU,
        "vx": [0.0] * _N_IMU,
        "vy": [0.0] * _N_IMU,
    }
    if xy_valid is not None:
        data["xy_valid"] = xy_valid
    return _FakeDataset(topic, 0, data)


def _make_attitude_dataset(yaw_rad=0.0):
    # Identity quaternion for yaw=0.0 (fixture's default): body==world,
    # matching this file's near-stationary/near-zero-yaw hover scenario.
    # Half-angle w=cos(yaw/2), z=sin(yaw/2) covers non-zero yaw too, for
    # tests that want to exercise the rotation itself.
    import math
    w, z = math.cos(yaw_rad / 2), math.sin(yaw_rad / 2)
    data = {
        "timestamp": [_T0_US + i * 20_000 for i in range(_N_IMU)],
        "q[0]": [w] * _N_IMU,
        "q[1]": [0.0] * _N_IMU,
        "q[2]": [0.0] * _N_IMU,
        "q[3]": [z] * _N_IMU,
    }
    return _FakeDataset(ATTITUDE_TOPIC, 0, data)


def _make_estimator_status_dataset():
    data = {
        "timestamp": [_T0_US + i * 1_000_000 for i in range(3)],
        "cs_mag_field_disturbed": [0, 0, 0],
        "fs_bad_acc_clipping": [0, 0, 0],
        "reject_hor_pos": [0, 0, 0],
    }
    return _FakeDataset(ESTIMATOR_STATUS_FLAGS_TOPIC, 0, data)


def _fake_ulog():
    return _FakeULog([
        _make_imu_dataset(),
        _make_gnss_dataset(),
        _make_groundtruth_dataset(),
        _make_estimator_status_dataset(),
        _make_attitude_dataset(),
    ])


@pytest.fixture
def output_root():
    d = tempfile.mkdtemp()
    yield d
    shutil.rmtree(d, ignore_errors=True)


@pytest.fixture
def patch_ulog(monkeypatch):
    """run_experiment_from_ulog does `from pyulog import ULog; ULog(path)`
    internally - patch the pyulog.ULog constructor so no real .ulg file
    or real pyulog parsing is needed."""
    def _fake_constructor(path):
        return _fake_ulog()
    monkeypatch.setattr("pyulog.ULog", _fake_constructor)


def test_run_experiment_from_ulog_writes_expected_artifacts(patch_ulog, output_root):
    exp_dir, raw_df, gnss_df, estimate_df, metrics = run_experiment_from_ulog(
        "fake_log.ulg", output_root=output_root,
    )

    for fname in (
        "config.json", "raw_data.csv", "estimate.csv",
        "metrics.json", "gnss_data.csv", "trajectory_plot.png",
        "px4_estimator_status.csv", "detector_vs_px4_status.csv",
    ):
        assert os.path.exists(os.path.join(exp_dir, fname)), f"missing {fname}"

    assert len(estimate_df) == _N_IMU
    assert len(gnss_df) == _N_GNSS
    assert not raw_df.empty


def test_metrics_have_expected_keys_and_are_small_for_hover(patch_ulog, output_root):
    _, raw_df, _, estimate_df, metrics = run_experiment_from_ulog(
        "fake_log.ulg", output_root=output_root,
    )

    assert metrics["reference_topic"] == "vehicle_local_position_groundtruth"
    assert metrics["n_matched_to_reference"] == len(raw_df)
    assert metrics["n_estimate_rows"] == len(estimate_df)
    assert metrics["detector_vs_px4_status_available"] is True
    assert metrics["detector_vs_px4_state_match_rate"] == 1.0
    # near-stationary hover with near-zero accel/GNSS noise -> small error
    assert metrics["rmse_pos_m"] < 1.0


def test_uses_provided_experiment_id_for_directory_name(patch_ulog, output_root):
    exp_dir, *_ = run_experiment_from_ulog(
        "fake_log.ulg", output_root=output_root, experiment_id="my_custom_run",
    )

    assert os.path.basename(exp_dir) == "my_custom_run"


def test_can_compare_against_px4_own_estimate_instead_of_groundtruth(monkeypatch, output_root):
    """groundtruth_topic is swappable to "vehicle_local_position" so this
    same code path covers Person N's open Week3 item ("compare against
    PX4's own estimate"), not just SITL ground truth."""
    def _fake_constructor(path):
        return _FakeULog([
            _make_imu_dataset(),
            _make_gnss_dataset(),
            _make_groundtruth_dataset(topic="vehicle_local_position"),
            _make_estimator_status_dataset(),
            _make_attitude_dataset(),
        ])
    monkeypatch.setattr("pyulog.ULog", _fake_constructor)

    _, _, _, _, metrics = run_experiment_from_ulog(
        "fake_log.ulg", output_root=output_root,
        groundtruth_topic="vehicle_local_position",
    )

    assert metrics["reference_topic"] == "vehicle_local_position"


def test_raises_clear_error_when_reference_topic_missing(monkeypatch, output_root):
    def _fake_constructor(path):
        return _FakeULog([
            _make_imu_dataset(), _make_gnss_dataset(), _make_attitude_dataset(),
        ])  # no groundtruth
    monkeypatch.setattr("pyulog.ULog", _fake_constructor)

    with pytest.raises(ValueError):
        run_experiment_from_ulog("fake_log.ulg", output_root=output_root)


def test_groundtruth_xy_valid_all_zero_does_not_break_replay(monkeypatch, output_root):
    """Regression test for a real bug: two separate real PX4/Gazebo SITL
    logs (one idle, one a genuinely flown 93s-armed trajectory) both had
    xy_valid == 0 for every single sample on
    vehicle_local_position_groundtruth. load_local_position_df's
    require_valid=True default silently produced zero usable rows in
    that case, which run_experiment_from_ulog surfaced as a confusing
    "no IMU rows matched ... within nanms tolerance" error (NaN
    tolerance from taking a diff of an empty/near-empty series) rather
    than the real problem. reference_require_valid now auto-defaults to
    False for the groundtruth topic specifically, so this must keep
    working even when xy_valid is present and entirely 0."""
    def _fake_constructor(path):
        return _FakeULog([
            _make_imu_dataset(),
            _make_gnss_dataset(),
            _make_groundtruth_dataset(xy_valid=[0] * _N_IMU),
            _make_attitude_dataset(),
        ])
    monkeypatch.setattr("pyulog.ULog", _fake_constructor)

    _, raw_df, _, _, metrics = run_experiment_from_ulog(
        "fake_log.ulg", output_root=output_root,
    )

    assert not raw_df.empty
    assert metrics["n_matched_to_reference"] > 0


def test_own_estimate_reference_still_filters_by_xy_valid_by_default(monkeypatch, output_root):
    """The auto-default only relaxes validity filtering for the
    groundtruth topic. When scoring against PX4's own fused estimate
    (vehicle_local_position) instead, xy_valid reflects real EKF
    convergence, so rows marked invalid should still be dropped by
    default - this is a correctness filter there, not a false negative
    to route around."""
    def _fake_constructor(path):
        # first half of the run "hasn't converged yet" (xy_valid=0),
        # second half has - only the second half should survive.
        half = _N_IMU // 2
        xy_valid = [0] * half + [1] * (_N_IMU - half)
        return _FakeULog([
            _make_imu_dataset(),
            _make_gnss_dataset(),
            _make_groundtruth_dataset(topic="vehicle_local_position", xy_valid=xy_valid),
            _make_attitude_dataset(),
        ])
    monkeypatch.setattr("pyulog.ULog", _fake_constructor)

    _, raw_df, _, _, metrics = run_experiment_from_ulog(
        "fake_log.ulg", output_root=output_root,
        groundtruth_topic="vehicle_local_position",
    )

    assert not raw_df.empty
    assert metrics["n_matched_to_reference"] < _N_IMU  # some rows correctly dropped


def test_stage1_stage2_wiring_applies_quaternion_rotation_to_accel():
    """run_experiment_from_ulog now loads the full attitude quaternion
    and threads it through convert_imu_samples (px4_conversion.py's
    2026-08-25 quaternion-rotation fix for the Week3 ~17x EKF-vs-PX4
    disagreement). This checks that wiring actually rotates accel, not
    just that the pipeline still runs without error."""
    from src.px4_adapter import load_attitude_quaternion_df, load_imu_samples
    from src.px4_conversion import common_t0_ns, convert_imu_samples

    ulog = _FakeULog([_make_imu_dataset(), _make_attitude_dataset(yaw_rad=math.pi / 2)])
    imu_samples = load_imu_samples(ulog)
    attitude_df = load_attitude_quaternion_df(ulog)
    t0 = common_t0_ns(imu_samples, [])

    measurements = convert_imu_samples(imu_samples, t0_ns=t0, attitude_df=attitude_df)

    # fixture body accel is forward=0.01, right=-0.01, down=-9.81 (see
    # _make_imu_dataset). At yaw=+90deg with no roll/pitch, the down
    # term's coefficient vanishes (see px4_conversion.py's
    # _rotate_body_to_ned_horizontal), so this reduces to the old
    # yaw-only result: north = -right = 0.01, east = forward = 0.01 -
    # different from the unrotated body values, proving the rotation
    # actually happened.
    assert measurements[0].ax == pytest.approx(0.01, abs=1e-9)
    assert measurements[0].ay == pytest.approx(0.01, abs=1e-9)
