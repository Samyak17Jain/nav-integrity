"""
Tests for src/ekf_3d.py.

Unit tests only, constructing inputs directly (the same pattern
tests/test_ekf.py uses for the 2D EKF) - this module isn't wired to
src/simulator.py or the real PX4 pipeline (see ekf_3d.py's module
docstring for why), so there's no end-to-end scenario to run yet.

Run with: pytest tests/test_ekf_3d.py -v
"""

from __future__ import annotations

import math
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.ekf_3d import (
    EKF3D,
    GRAVITY_NED_MPS2,
    _process_model,
    _quat_delta,
    _quat_from_rpy,
    _quat_multiply,
    _quat_normalize,
    _quat_rotation_matrix,
    _wrap_angle,
    _yaw_from_quat,
)

IDENTITY_Q = np.array([1.0, 0.0, 0.0, 0.0])


def _quat_from_yaw(yaw_rad: float) -> np.ndarray:
    return np.array([math.cos(yaw_rad / 2), 0.0, 0.0, math.sin(yaw_rad / 2)])


def make_filter(dt=0.02, x0=None, P0=None):
    return EKF3D(dt=dt, x0=x0, P0=P0)


# ---------------------------------------------------------------------
# Quaternion helpers
# ---------------------------------------------------------------------

def test_quat_normalize_handles_zero():
    assert _quat_normalize(np.zeros(4)) == pytest.approx(IDENTITY_Q)


def test_quat_normalize_unit_input_unchanged():
    q = _quat_from_yaw(math.pi / 3)
    assert _quat_normalize(q) == pytest.approx(q, abs=1e-9)


def test_quat_multiply_identity_is_neutral():
    q = _quat_from_yaw(math.pi / 4)
    assert _quat_multiply(IDENTITY_Q, q) == pytest.approx(q, abs=1e-9)
    assert _quat_multiply(q, IDENTITY_Q) == pytest.approx(q, abs=1e-9)


def test_quat_rotation_matrix_identity_is_eye():
    R = _quat_rotation_matrix(IDENTITY_Q)
    assert R == pytest.approx(np.eye(3), abs=1e-9)


def test_quat_rotation_matrix_matches_yaw_90_worked_example():
    """docs/coordinate_frames.md's worked example, reused throughout
    this sprint: at yaw=+90deg, body forward -> world East, body
    right -> world South (north = -right)."""
    R = _quat_rotation_matrix(_quat_from_yaw(math.pi / 2))
    forward_right_down = np.array([1.0, 0.0, 0.0])  # pure body-forward
    world = R @ forward_right_down
    assert world[0] == pytest.approx(0.0, abs=1e-9)  # north
    assert world[1] == pytest.approx(1.0, abs=1e-9)  # east


def test_quat_delta_zero_omega_is_identity():
    delta = _quat_delta(np.zeros(3), dt=0.02)
    assert delta == pytest.approx(IDENTITY_Q, abs=1e-9)


def test_quat_delta_integrates_known_yaw_rate():
    """Constant yaw rate omega_z for dt should produce a delta-yaw
    rotation of omega_z * dt."""
    omega_z = 1.0  # rad/s
    dt = 0.1
    delta = _quat_delta(np.array([0.0, 0.0, omega_z]), dt)
    expected = _quat_from_yaw(omega_z * dt)
    assert delta == pytest.approx(expected, abs=1e-6)


def test_yaw_from_quat_matches_known_angles():
    for yaw_deg in (0, 45, 90, 179, -90, -179):
        yaw_rad = math.radians(yaw_deg)
        assert _yaw_from_quat(_quat_from_yaw(yaw_rad)) == pytest.approx(yaw_rad, abs=1e-6)


def test_wrap_angle_handles_seam():
    assert _wrap_angle(math.radians(350)) == pytest.approx(math.radians(-10), abs=1e-6)
    assert _wrap_angle(math.radians(-350)) == pytest.approx(math.radians(10), abs=1e-6)


# ---------------------------------------------------------------------
# Process model physics
# ---------------------------------------------------------------------

def test_process_model_stationary_level_vehicle_stays_put():
    """At rest, level: raw accel reads ~[0,0,-g] (specific force),
    which combined with +g_NED gravity should give zero true
    acceleration - position/velocity/attitude should not change."""
    x0 = np.zeros(16)
    x0[9:13] = IDENTITY_Q
    u = np.array([0.0, 0.0, -GRAVITY_NED_MPS2, 0.0, 0.0, 0.0])

    x1 = _process_model(x0, u, dt=0.1)

    assert x1[0:3] == pytest.approx([0, 0, 0], abs=1e-9)  # position
    assert x1[3:6] == pytest.approx([0, 0, 0], abs=1e-9)  # velocity
    assert x1[9:13] == pytest.approx(IDENTITY_Q, abs=1e-9)  # attitude


def test_process_model_free_horizontal_accel_matches_kinematics():
    """Level vehicle, pure forward (north) specific force on top of
    the gravity-cancelling term: straight-line double-integration
    should match basic kinematics exactly (linear in this case, no
    rotation involved)."""
    x0 = np.zeros(16)
    x0[9:13] = IDENTITY_Q
    a_extra = 2.0  # m/s^2 of real forward acceleration
    u = np.array([a_extra, 0.0, -GRAVITY_NED_MPS2, 0.0, 0.0, 0.0])
    dt = 0.1

    x1 = _process_model(x0, u, dt)

    assert x1[3] == pytest.approx(a_extra * dt, abs=1e-9)  # vx
    assert x1[0] == pytest.approx(0.5 * a_extra * dt**2, abs=1e-9)  # px


def test_process_model_gyro_rotates_attitude():
    x0 = np.zeros(16)
    x0[9:13] = IDENTITY_Q
    yaw_rate = 0.5  # rad/s
    u = np.array([0.0, 0.0, -GRAVITY_NED_MPS2, 0.0, 0.0, yaw_rate])
    dt = 0.2

    x1 = _process_model(x0, u, dt)

    assert _yaw_from_quat(x1[9:13]) == pytest.approx(yaw_rate * dt, abs=1e-6)


def test_process_model_subtracts_bias():
    """A nonzero accel bias should be subtracted before integration -
    an accel reading that exactly equals gravity-cancelling PLUS the
    bias should look like zero true acceleration once bias is
    accounted for."""
    x0 = np.zeros(16)
    x0[9:13] = IDENTITY_Q
    bias = np.array([0.3, -0.2, 0.1])
    x0[6:9] = bias
    u = np.array([bias[0], bias[1], -GRAVITY_NED_MPS2 + bias[2], 0.0, 0.0, 0.0])

    x1 = _process_model(x0, u, dt=0.1)

    assert x1[3:6] == pytest.approx([0, 0, 0], abs=1e-9)


# ---------------------------------------------------------------------
# EKF3D: predict()
# ---------------------------------------------------------------------

def test_predict_keeps_quaternion_normalized():
    ekf = make_filter()
    for _ in range(50):
        ekf.predict(
            a_measured=np.array([0.1, -0.05, -GRAVITY_NED_MPS2 + 0.02]),
            w_measured=np.array([0.01, -0.02, 0.05]),
        )
    assert np.linalg.norm(ekf.quaternion) == pytest.approx(1.0, abs=1e-6)


def test_predict_stationary_covariance_grows_but_stays_finite():
    ekf = make_filter()
    p0 = np.trace(ekf.P)
    for _ in range(20):
        ekf.predict(np.array([0.0, 0.0, -GRAVITY_NED_MPS2]), np.zeros(3))
    assert np.all(np.isfinite(ekf.P))
    assert np.trace(ekf.P) >= p0  # uncertainty shouldn't shrink from prediction alone


def test_predict_no_motion_state_unchanged():
    ekf = make_filter()
    for _ in range(10):
        ekf.predict(np.array([0.0, 0.0, -GRAVITY_NED_MPS2]), np.zeros(3))
    assert ekf.position == pytest.approx([0, 0, 0], abs=1e-6)
    assert ekf.velocity == pytest.approx([0, 0, 0], abs=1e-6)


# ---------------------------------------------------------------------
# EKF3D: measurement updates
# ---------------------------------------------------------------------

def test_update_gnss_pulls_position_toward_measurement():
    ekf = make_filter()
    nis = ekf.update_gnss(np.array([10.0, -5.0]))

    assert nis >= 0
    assert ekf.position[0] > 0  # pulled toward 10
    assert ekf.position[1] < 0  # pulled toward -5


def test_update_gnss_rejects_outlier_when_gated():
    ekf = make_filter()
    ekf.update_gnss(np.array([0.1, 0.1]))  # settle P down a bit first
    x_before = ekf.x.copy()

    nis = ekf.update_gnss(np.array([1000.0, 1000.0]), gate_threshold=5.991)

    assert ekf.last_update_accepted is False
    assert ekf.x == pytest.approx(x_before)
    assert nis > 5.991


def test_update_baro_pulls_altitude_toward_measurement():
    ekf = make_filter()
    ekf.update_baro(z_altitude=50.0)  # 50m up -> pz should move toward -50

    assert ekf.position[2] < 0


def test_update_mag_heading_pulls_yaw_toward_measurement():
    """Vehicle thinks it's facing yaw=0 (North); a magnetometer reading
    consistent with facing East (yaw=+90deg, world mag field assumed
    along [1,0,0]) should pull the yaw estimate toward +90deg."""
    ekf = make_filter()
    ekf.P[12, 12] = 0.5  # give the yaw-relevant quaternion component some initial uncertainty

    # World mag field along North (world = [1,0,0]); body reading for a
    # vehicle actually facing East is the field expressed in that body
    # frame: R(yaw=90)^T @ [1,0,0] = [0,-1,0].
    mag_body = np.array([0.0, -1.0, 0.0])

    yaw_before = ekf.yaw
    ekf.update_mag_heading(mag_body)

    assert abs(ekf.yaw) > abs(yaw_before)  # moved away from 0, toward +90deg
    assert ekf.yaw > 0


def test_update_mag_heading_tilt_compensates_using_current_roll_pitch():
    """With nonzero roll, the raw body reading isn't a pure horizontal
    vector - tilt compensation (using the filter's current roll/pitch,
    which is correct here) must still recover the true yaw. This is
    the case that actually exercises _roll_pitch_from_quat()/
    _quat_from_rpy() - the level case above happens to pass even with
    a naive (buggy) implementation since roll=pitch=0 makes tilt
    compensation a no-op regardless."""
    true_roll, true_pitch, true_yaw = math.radians(30), 0.0, math.radians(45)
    true_q = _quat_from_rpy(true_roll, true_pitch, true_yaw)
    world_north = np.array([1.0, 0.0, 0.0])
    mag_body = _quat_rotation_matrix(true_q).T @ world_north

    # Filter's current estimate has the CORRECT roll/pitch (as if
    # already known from accel/gravity leveling) but a WRONG yaw.
    x0 = np.zeros(16)
    x0[9:13] = _quat_from_rpy(true_roll, true_pitch, 0.0)
    ekf = make_filter(x0=x0)
    ekf.P[12, 12] = 0.5

    # A single update with a finite Kalman gain only partially
    # corrects (not an exact snap to the true value) - check it moves
    # substantially toward the true yaw, not that it lands on it.
    yaw_before = ekf.yaw
    ekf.update_mag_heading(mag_body)

    assert abs(ekf.yaw - true_yaw) < abs(yaw_before - true_yaw)
    assert ekf.yaw == pytest.approx(true_yaw, abs=0.1)


def test_update_mag_heading_no_op_when_already_correct():
    ekf = make_filter()
    ekf.P[12, 12] = 0.5
    mag_body = np.array([1.0, 0.0, 0.0])  # consistent with yaw=0, matches current estimate

    ekf.update_mag_heading(mag_body)

    assert ekf.yaw == pytest.approx(0.0, abs=1e-6)


def test_updates_keep_quaternion_normalized():
    ekf = make_filter()
    ekf.update_gnss(np.array([1.0, 1.0]))
    ekf.update_baro(2.0)
    ekf.update_mag_heading(np.array([1.0, 0.0, 0.0]))
    assert np.linalg.norm(ekf.quaternion) == pytest.approx(1.0, abs=1e-6)


def test_accessors_match_state_slices():
    x0 = np.arange(16, dtype=float)
    x0[9:13] = _quat_normalize(x0[9:13])
    ekf = make_filter(x0=x0)

    assert ekf.position == pytest.approx(x0[0:3])
    assert ekf.velocity == pytest.approx(x0[3:6])
    assert ekf.accel_bias == pytest.approx(x0[6:9])
    assert ekf.quaternion == pytest.approx(x0[9:13])
    assert ekf.gyro_bias == pytest.approx(x0[13:16])
