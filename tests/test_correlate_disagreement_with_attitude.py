"""Tests for scripts/correlate_disagreement_with_attitude.py.

Uses the same fake ULog/dataset stub pattern as test_px4_adapter.py and
test_runner_ulog_replay.py so these run without a real .ulg file.
"""
import importlib.util
import math
import os
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_SPEC = importlib.util.spec_from_file_location(
    "correlate_disagreement_with_attitude",
    os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "scripts", "correlate_disagreement_with_attitude.py",
    ),
)
correlate = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(correlate)

from src.px4_adapter import ATTITUDE_TOPIC, GNSS_TOPIC, IMU_TOPIC  # noqa: E402


class _FakeDataset:
    def __init__(self, name, multi_id, data):
        self.name = name
        self.multi_id = multi_id
        self.data = data


class _FakeULog:
    def __init__(self, data_list):
        self.data_list = data_list


def _make_attitude_dataset(timestamps_us, yaws_rad, roll_rad=0.0, pitch_rad=0.0):
    cr, sr = math.cos(roll_rad / 2), math.sin(roll_rad / 2)
    cp, sp = math.cos(pitch_rad / 2), math.sin(pitch_rad / 2)
    q0, q1, q2, q3 = [], [], [], []
    for yaw in yaws_rad:
        cy, sy = math.cos(yaw / 2), math.sin(yaw / 2)
        q0.append(cy * cp * cr + sy * sp * sr)
        q1.append(cy * cp * sr - sy * sp * cr)
        q2.append(sy * cp * sr + cy * sp * cr)
        q3.append(sy * cp * cr - cy * sp * sr)
    data = {"timestamp": timestamps_us, "q[0]": q0, "q[1]": q1, "q[2]": q2, "q[3]": q3}
    return _FakeDataset(ATTITUDE_TOPIC, 0, data)


def test_attach_attitude_nearest_matches_roll_pitch_yaw():
    ulog = _FakeULog([
        _make_attitude_dataset([1_000_000, 1_020_000], [0.0, math.pi / 2], roll_rad=math.radians(10)),
    ])
    disagreement_df = pd.DataFrame({
        "t": [0.0, 0.02],
        "true_x": [0.0, 1.0], "true_y": [0.0, 1.0],
        "est_x": [0.1, 1.2], "est_y": [0.1, 1.3],
        "disagreement_m": [0.1414, 0.3606],
    })

    merged = correlate.attach_attitude(disagreement_df, ulog, t0_ns=1_000_000 * 1000)

    assert len(merged) == 2
    assert merged["roll_rad"].iloc[0] == pytest.approx(math.radians(10), abs=1e-6)
    assert merged["yaw_rad"].iloc[1] == pytest.approx(math.pi / 2, abs=1e-6)


def test_attach_attitude_drops_unmatched_rows():
    ulog = _FakeULog([_make_attitude_dataset([1_000_000], [0.0])])
    disagreement_df = pd.DataFrame({
        "t": [0.0, 5.0],  # second row is 5s away from the only attitude sample
        "true_x": [0.0, 0.0], "true_y": [0.0, 0.0],
        "est_x": [0.0, 0.0], "est_y": [0.0, 0.0],
        "disagreement_m": [0.0, 0.0],
    })

    merged = correlate.attach_attitude(disagreement_df, ulog, t0_ns=1_000_000 * 1000)

    assert len(merged) == 1


def test_compute_angular_rate_df_matches_known_constant_rate():
    """Yaw sweeping 0 -> 90deg over 20ms is a constant 90deg/0.02s = 4500deg/s
    (deliberately fast, to keep the numbers easy to check by hand)."""
    ulog = _FakeULog([_make_attitude_dataset([1_000_000, 1_020_000], [0.0, math.pi / 2])])

    df = correlate.compute_angular_rate_df(ulog, t0_ns=1_000_000 * 1000)

    assert len(df) == 1
    assert df["angular_rate_radps"].iloc[0] == pytest.approx((math.pi / 2) / 0.02, rel=1e-6)
    assert df["t"].iloc[0] == pytest.approx(0.01, abs=1e-9)  # interval midpoint


def test_compute_angular_rate_df_zero_when_attitude_constant():
    ulog = _FakeULog([_make_attitude_dataset([1_000_000, 1_020_000, 1_040_000], [0.3, 0.3, 0.3])])

    df = correlate.compute_angular_rate_df(ulog, t0_ns=1_000_000 * 1000)

    # float noise in the dot-product/arccos chain can leave a tiny
    # nonzero residual even for bit-identical quaternions - abs=1e-4
    # comfortably absorbs that while still meaningfully checking "near zero".
    assert (df["angular_rate_radps"] < 1e-4).all()


def test_compute_angular_rate_df_empty_with_fewer_than_two_samples():
    ulog = _FakeULog([_make_attitude_dataset([1_000_000], [0.0])])

    df = correlate.compute_angular_rate_df(ulog, t0_ns=1_000_000 * 1000)

    assert df.empty
    assert list(df.columns) == ["t", "angular_rate_radps"]


def test_attach_angular_rate_merges_onto_disagreement_frame():
    ulog = _FakeULog([_make_attitude_dataset([1_000_000, 1_020_000], [0.0, math.pi / 2])])
    merged = pd.DataFrame({"t": [0.01], "disagreement_m": [1.5]})

    result = correlate.attach_angular_rate(merged, ulog, t0_ns=1_000_000 * 1000)

    assert result["angular_rate_radps"].iloc[0] == pytest.approx((math.pi / 2) / 0.02, rel=1e-6)


def test_rmse_by_angular_rate_threshold_splits_correctly():
    merged = pd.DataFrame({
        "disagreement_m": [0.1, 0.2, 10.0, 12.0],
        "angular_rate_radps": [0.0, 0.1, 5.0, 6.0],
    })

    result = correlate.rmse_by_angular_rate_threshold(merged, threshold_radps=1.0)

    assert result["low_rate"]["n"] == 2
    assert result["high_rate"]["n"] == 2
    assert result["high_rate"]["max_m"] == 12.0
    # the two high-rate rows (10.0, 12.0) dominate the squared error
    assert result["high_rate"]["share_of_squared_error"] > 0.99


def test_rmse_by_angular_rate_threshold_handles_empty_bucket():
    merged = pd.DataFrame({"disagreement_m": [0.1, 0.2], "angular_rate_radps": [0.0, 0.1]})

    result = correlate.rmse_by_angular_rate_threshold(merged, threshold_radps=1.0)

    assert result["high_rate"]["n"] == 0
    assert result["low_rate"]["n"] == 2


def test_yaw_cross_check_reports_zero_diff_when_matching(capsys):
    yaw = math.pi / 4
    ulog = _FakeULog([
        _make_attitude_dataset([1_000_000, 1_020_000], [yaw, yaw]),
        _FakeDataset("vehicle_local_position", 0, {
            "timestamp": [1_000_000, 1_020_000],
            "heading": [yaw, yaw],
        }),
    ])

    correlate.yaw_cross_check(ulog, t0_ns=1_000_000 * 1000)

    out = capsys.readouterr().out
    assert "mean abs diff: 0.00 deg" in out


def test_yaw_cross_check_reports_nonzero_diff():
    ulog = _FakeULog([
        _make_attitude_dataset([1_000_000], [math.radians(90)]),
        _FakeDataset("vehicle_local_position", 0, {
            "timestamp": [1_000_000],
            "heading": [math.radians(80)],
        }),
    ])

    import io
    from contextlib import redirect_stdout
    buf = io.StringIO()
    with redirect_stdout(buf):
        correlate.yaw_cross_check(ulog, t0_ns=1_000_000 * 1000)

    assert "mean abs diff: 10.00 deg" in buf.getvalue()


def test_yaw_cross_check_skips_when_heading_field_missing(capsys):
    ulog = _FakeULog([
        _make_attitude_dataset([1_000_000], [0.0]),
        _FakeDataset("vehicle_local_position", 0, {"timestamp": [1_000_000], "x": [0.0], "y": [0.0]}),
    ])

    correlate.yaw_cross_check(ulog, t0_ns=1_000_000 * 1000)

    assert "Skipping yaw cross-check" in capsys.readouterr().out


def test_yaw_cross_check_skips_when_topic_missing(capsys):
    ulog = _FakeULog([_make_attitude_dataset([1_000_000], [0.0])])

    correlate.yaw_cross_check(ulog, t0_ns=1_000_000 * 1000)

    assert "Skipping yaw cross-check" in capsys.readouterr().out


def test_compute_disagreement_df_end_to_end(monkeypatch, tmp_path):
    """Smoke test: compute_disagreement_df wires run_experiment_from_ulog's
    output into a per-sample disagreement series without error, using the
    same fake-ULog hover fixture pattern as test_runner_ulog_replay.py."""
    t0_us = 1_000_000
    n = 20
    imu_data = {
        "timestamp": [t0_us + i * 20_000 for i in range(n)],
        "gyro_rad[0]": [0.0] * n, "gyro_rad[1]": [0.0] * n, "gyro_rad[2]": [0.0] * n,
        "accelerometer_m_s2[0]": [0.01] * n, "accelerometer_m_s2[1]": [-0.01] * n,
        "accelerometer_m_s2[2]": [-9.81] * n,
    }
    gnss_data = {
        "timestamp": [t0_us + i * 200_000 for i in range(2)],
        "latitude_deg": [47.397742] * 2, "longitude_deg": [8.545594] * 2,
        "vel_n_m_s": [0.0] * 2, "vel_e_m_s": [0.0] * 2,
        "fix_type": [3] * 2, "satellites_used": [10] * 2, "hdop": [0.7] * 2, "vdop": [1.1] * 2,
    }
    px4_estimate_data = {
        "timestamp": [t0_us + i * 20_000 for i in range(n)],
        "x": [0.0] * n, "y": [0.0] * n, "vx": [0.0] * n, "vy": [0.0] * n,
    }

    def _fake_constructor(path):
        return _FakeULog([
            _FakeDataset(IMU_TOPIC, 0, imu_data),
            _FakeDataset(GNSS_TOPIC, 0, gnss_data),
            _FakeDataset("vehicle_local_position", 0, px4_estimate_data),
            _make_attitude_dataset([t0_us + i * 20_000 for i in range(n)], [0.0] * n),
        ])
    monkeypatch.setattr("pyulog.ULog", _fake_constructor)
    monkeypatch.chdir(tmp_path)

    df = correlate.compute_disagreement_df("fake_log.ulg")

    assert not df.empty
    assert "disagreement_m" in df.columns
    assert (df["disagreement_m"] >= 0).all()
