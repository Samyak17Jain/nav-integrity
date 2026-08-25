"""
3D Extended Kalman Filter with orientation, barometer, and magnetometer
fusion — implements docs/estimator_design.md section 6's documented
"3D and orientation upgrade path" (Person N's Week1 design, scoped but
not implemented until now).

WHY A NEW FILE INSTEAD OF EXTENDING src/ekf.py: this is Person N's
owned file ("nobody else touches this file's math", ROADMAP.md), and
the entire real-log/synthetic-scenario pipeline validated this sprint
(the 866.84cm -> 627.27cm EKF-vs-PX4 investigation, all Week1-4
benchmarks) depends on `EKF`/`run_estimator()`'s exact current
behavior. Rewriting that in place risks silently regressing already-
validated results. This module is purely additive: `src/ekf.py` is
byte-for-byte unchanged. N (or the team) can review this and decide
whether/how to merge or supersede the 2D filter with it.

SCOPE OF WHAT'S ACTUALLY DONE HERE: the estimator math itself -
3D position/velocity/attitude/accel-bias/gyro-bias state, gravity-
compensated body->NED rotation, and GNSS/barometer/magnetometer
measurement updates - implemented and unit-tested in isolation
(constructing inputs directly, the same way tests/test_ekf.py already
tests EKF.predict()/update() without going through the full
simulator/PX4 pipeline).

NOT DONE HERE, DELIBERATELY: wiring this to src/simulator.py (2D-only,
generates no gyro/attitude/altitude/magnetometer data) or the real PX4
pipeline (src/px4_adapter.py currently only carries yaw-rate gyro
(`gz`), not the full 3-axis gx/gy/gz this class's predict() needs, and
there's no barometer/magnetometer ingestion at all). That's a separate,
larger integration task touching data_io.py/interfaces.py/simulator.py
- shared, foundational schemas - which needs its own team decision, not
something to bolt on silently alongside this. See this module's bottom
section for exactly what that would require.

State vector (16 elements), extending docs/estimator_design.md
section 6's sketch:

    x = [px, py, pz, vx, vy, vz, bax, bay, baz, qw, qx, qy, qz, bgx, bgy, bgz]^T
        px, py, pz    - position, NED, metres (x=north, y=east, z=down)
        vx, vy, vz    - velocity, same frame, m/s
        bax, bay, baz - accelerometer bias, body frame, m/s^2
        qw, qx, qy, qz - unit quaternion, body->NED rotation
        bgx, bgy, bgz - gyroscope bias, body frame, rad/s

Process model per IMU step (dt, raw body-frame accel a_meas, raw
body-frame gyro w_meas):

    a_true_body = a_meas - b_a
    w_true_body = w_meas - b_g
    a_world     = R(q) @ a_true_body + g_NED      (g_NED = [0, 0, +9.81])
    v_{k+1}     = v_k + a_world * dt
    p_{k+1}     = p_k + v_k*dt + 0.5*a_world*dt^2
    q_{k+1}     = normalize(q_k (x) exp(w_true_body * dt))   (x)=quaternion product
    b_a, b_g    unchanged (random walk via process noise)

Gravity sign: derived and cross-checked against
src/px4_conversion.py's real-log-validated rotation work this same
sprint (docs/px4_comparison.md) - at rest, level, R=I, raw specific
force a_meas ≈ [0,0,-9.81] (matches docs/px4_raw_vs_fused.md's
measured -9.8 on the body-down axis at rest), so a_world = [0,0,-9.81]
+ [0,0,+9.81] = 0, correctly giving zero true acceleration for a
stationary vehicle. This is the derivation docs/estimator_design.md
section 6 explicitly flagged as needing to be done carefully against
NED rather than copied from an ENU reference - done here, and it's the
same NED-down-positive convention already validated in
src/px4_conversion.py this sprint.

R(q) is nonlinear in q, which is what makes this a genuine EKF (not a
relabeled linear KF the way src/ekf.py's 2D model is). Rather than
hand-deriving the process/measurement Jacobians analytically - easy to
get subtly wrong (sign errors, missed cross-terms) in a from-scratch
16-state nonlinear filter, and hard to catch by testing alone - this
implementation computes them NUMERICALLY (central finite differences)
directly from _process_model()/measurement functions as literally
written. This guarantees the linearization is always consistent with
the actual nonlinear model, at the cost of ~2*(16+6) extra evaluations
of cheap vector algebra per predict() - not measurable at this
project's data rates (tens of thousands of samples per log).

KNOWN SIMPLIFICATION, OBSERVED IN TESTING: this is a full-quaternion
(not error-state) EKF. The quaternion block of P is technically
over-parameterized (4 elements for 3 rotational degrees of freedom) -
a well-documented inconsistency of this style of filter versus a
proper multiplicative error-state EKF. This isn't just theoretical:
tests/test_ekf_3d.py found that repeated update_mag_heading() calls
with a large initial quaternion covariance and a confident measurement
(aggressive Kalman gain) can drive the yaw estimate to diverge rather
than converge, because the additive K@innovation correction isn't
constrained to stay on the unit-quaternion manifold between
normalizations. A single update behaves correctly and predictably
(see that test); this is a real limitation worth fixing (e.g. a
proper multiplicative/error-state quaternion update) before relying
on this filter under large initial attitude uncertainty or repeated
aggressive corrections, not just a cosmetic footnote.
"""

from __future__ import annotations

import math

import numpy as np

GRAVITY_NED_MPS2 = 9.81  # down-positive; see module docstring's derivation

STATE_DIM = 16
_POS = slice(0, 3)
_VEL = slice(3, 6)
_ABIAS = slice(6, 9)
_QUAT = slice(9, 13)
_GBIAS = slice(13, 16)

INPUT_DIM = 6  # [ax, ay, az, gx, gy, gz], raw body-frame accel + gyro

_JACOBIAN_EPS = 1e-6


# ---------------------------------------------------------------------
# Quaternion helpers (w, x, y, z / Hamilton convention throughout, same
# as src/px4_adapter.py's PX4 quaternion handling this sprint).
# ---------------------------------------------------------------------

def _quat_normalize(q: np.ndarray) -> np.ndarray:
    norm = np.linalg.norm(q)
    if norm == 0.0:
        return np.array([1.0, 0.0, 0.0, 0.0])
    return q / norm


def _quat_multiply(q1: np.ndarray, q2: np.ndarray) -> np.ndarray:
    """Hamilton product q1 (x) q2."""
    w1, x1, y1, z1 = q1
    w2, x2, y2, z2 = q2
    return np.array([
        w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2,
        w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
        w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
        w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2,
    ])


def _quat_rotation_matrix(q: np.ndarray) -> np.ndarray:
    """Full 3x3 body->NED rotation matrix from a unit quaternion.

    Same standard formula used (and real-log validated) in
    src/px4_conversion.py's _rotate_body_to_ned_horizontal() this
    sprint - this is the full 3x3 version, needed here since pz/vz
    make the down component load-bearing (it wasn't for the 2D-only
    horizontal rotation in px4_conversion.py).
    """
    w, x, y, z = q
    return np.array([
        [1.0 - 2.0 * (y**2 + z**2), 2.0 * (x * y - w * z), 2.0 * (x * z + w * y)],
        [2.0 * (x * y + w * z), 1.0 - 2.0 * (x**2 + z**2), 2.0 * (y * z - w * x)],
        [2.0 * (x * z - w * y), 2.0 * (y * z + w * x), 1.0 - 2.0 * (x**2 + y**2)],
    ])


def _quat_delta(omega: np.ndarray, dt: float) -> np.ndarray:
    """Incremental rotation quaternion for body-frame angular velocity
    `omega` (rad/s) over `dt`, via the exponential map. Falls back to a
    first-order (small-angle) approximation when the rotation angle is
    near zero, avoiding a division by ~zero axis norm."""
    angle = float(np.linalg.norm(omega)) * dt
    if angle < 1e-8:
        half = 0.5 * dt
        return _quat_normalize(np.array([1.0, omega[0] * half, omega[1] * half, omega[2] * half]))

    axis = omega / np.linalg.norm(omega)
    half_angle = angle / 2.0
    s = math.sin(half_angle)
    return np.array([math.cos(half_angle), axis[0] * s, axis[1] * s, axis[2] * s])


def _yaw_from_quat(q: np.ndarray) -> float:
    """Yaw (rad), same atan2 formula used throughout this sprint
    (src/px4_adapter.py's load_attitude_rpy_df)."""
    w, x, y, z = q
    return math.atan2(2.0 * (w * z + x * y), 1.0 - 2.0 * (y**2 + z**2))


def _roll_pitch_from_quat(q: np.ndarray) -> tuple[float, float]:
    """Roll, pitch (rad) - same ZYX-Euler formulas as
    src/px4_adapter.py's load_attitude_rpy_df. Used only for tilt
    compensation (update_mag_heading()); yaw is deliberately excluded
    since that's the quantity being measured, not an input to the
    measurement."""
    w, x, y, z = q
    roll = math.atan2(2.0 * (w * x + y * z), 1.0 - 2.0 * (x**2 + y**2))
    pitch = math.asin(max(-1.0, min(1.0, 2.0 * (w * y - z * x))))
    return roll, pitch


def _quat_from_rpy(roll: float, pitch: float, yaw: float) -> np.ndarray:
    """ZYX-Euler (yaw, then pitch, then roll) -> quaternion (w,x,y,z)."""
    cr, sr = math.cos(roll / 2), math.sin(roll / 2)
    cp, sp = math.cos(pitch / 2), math.sin(pitch / 2)
    cy, sy = math.cos(yaw / 2), math.sin(yaw / 2)
    return np.array([
        cy * cp * cr + sy * sp * sr,
        cy * cp * sr - sy * sp * cr,
        sy * cp * sr + cy * sp * cr,
        sy * cp * cr - cy * sp * sr,
    ])


def _wrap_angle(angle: float) -> float:
    """Wrap an angle difference to [-pi, pi]."""
    return math.atan2(math.sin(angle), math.cos(angle))


# ---------------------------------------------------------------------
# Process model + numeric Jacobians
# ---------------------------------------------------------------------

def _process_model(x: np.ndarray, u: np.ndarray, dt: float) -> np.ndarray:
    """f(x, u) -> x_next. u = [ax, ay, az, gx, gy, gz] raw body-frame
    accel + gyro. See module docstring for the full derivation."""
    p, v, ba = x[_POS], x[_VEL], x[_ABIAS]
    q, bg = x[_QUAT], x[_GBIAS]
    a_meas, w_meas = u[0:3], u[3:6]

    a_true_body = a_meas - ba
    w_true_body = w_meas - bg

    a_world = _quat_rotation_matrix(q) @ a_true_body + np.array([0.0, 0.0, GRAVITY_NED_MPS2])

    v_next = v + a_world * dt
    p_next = p + v * dt + 0.5 * a_world * dt**2
    q_next = _quat_normalize(_quat_multiply(q, _quat_delta(w_true_body, dt)))

    return np.concatenate([p_next, v_next, ba, q_next, bg])


def _numeric_jacobian(f, x: np.ndarray, eps: float = _JACOBIAN_EPS) -> np.ndarray:
    """Central-difference Jacobian of f: R^n -> R^m at x, shape (m, n)."""
    n = len(x)
    f0 = f(x)
    m = len(f0)
    J = np.zeros((m, n))
    for j in range(n):
        dx = np.zeros(n)
        dx[j] = eps
        J[:, j] = (f(x + dx) - f(x - dx)) / (2.0 * eps)
    return J


class EKF3D:
    """3D EKF with orientation, accel bias, and gyro bias state. See
    module docstring for the full design and its deliberate scope
    boundary (estimator math only, not wired to a data pipeline)."""

    def __init__(
        self,
        dt: float,
        accel_noise_std: float = 0.05,
        gyro_noise_std: float = 0.01,
        accel_bias_noise_std: float = 0.01,
        gyro_bias_noise_std: float = 0.001,
        gnss_noise_std: float = 1.5,
        baro_noise_std: float = 0.5,
        mag_heading_noise_std: float = math.radians(5.0),
        x0: np.ndarray | None = None,
        P0: np.ndarray | None = None,
    ):
        """
        Parameters
        ----------
        dt : nominal IMU time step (s).
        accel_noise_std, gyro_noise_std : IMU measurement noise (m/s^2, rad/s).
        accel_bias_noise_std, gyro_bias_noise_std : bias random-walk noise.
        gnss_noise_std : GNSS horizontal position noise (m).
        baro_noise_std : barometer altitude noise (m).
        mag_heading_noise_std : tilt-compensated magnetometer heading
            noise (rad) - see update_mag_heading()'s docstring and
            docs/magnetometer_failure_modes.md for why this is modeled
            as a heading measurement, not full 3-axis field fusion.
        x0 : optional initial state (16,). Defaults to zero position/
            velocity/bias, identity quaternion (level, facing North).
        P0 : optional initial covariance (16, 16).
        """
        self.dt = dt
        self.x = np.zeros(STATE_DIM) if x0 is None else np.asarray(x0, dtype=float).copy()
        if x0 is None:
            self.x[_QUAT] = np.array([1.0, 0.0, 0.0, 0.0])

        self.P = (
            np.diag([5.0, 5.0, 5.0, 2.0, 2.0, 2.0, 0.5, 0.5, 0.5, 0.05, 0.05, 0.05, 0.05, 0.01, 0.01, 0.01])
            if P0 is None
            else np.asarray(P0, dtype=float).copy()
        )

        self._accel_noise_var = accel_noise_std**2
        self._gyro_noise_var = gyro_noise_std**2

        self._Q_bias_rw = np.zeros((STATE_DIM, STATE_DIM))
        for i in range(6, 9):
            self._Q_bias_rw[i, i] = (accel_bias_noise_std**2) * dt
        for i in range(13, 16):
            self._Q_bias_rw[i, i] = (gyro_bias_noise_std**2) * dt

        self._R_gnss = np.diag([gnss_noise_std**2, gnss_noise_std**2])
        self._R_baro = baro_noise_std**2
        self._R_mag = mag_heading_noise_std**2

        self.last_nis: float | None = None
        self.last_update_accepted: bool | None = None

    # -- propagation ----------------------------------------------------

    def predict(self, a_measured: np.ndarray, w_measured: np.ndarray, dt: float | None = None) -> np.ndarray:
        """Propagate state and covariance using raw (bias-uncorrected)
        body-frame accel [ax,ay,az] and gyro [gx,gy,gz] readings."""
        dt = self.dt if dt is None else dt
        a_measured = np.asarray(a_measured, dtype=float)
        w_measured = np.asarray(w_measured, dtype=float)
        u = np.concatenate([a_measured, w_measured])

        f_x = lambda xi: _process_model(xi, u, dt)  # noqa: E731
        f_u = lambda ui: _process_model(self.x, ui, dt)  # noqa: E731

        F = _numeric_jacobian(f_x, self.x)
        G = _numeric_jacobian(f_u, u)

        noise_cov = np.diag([self._accel_noise_var] * 3 + [self._gyro_noise_var] * 3)
        Q = G @ noise_cov @ G.T + self._Q_bias_rw

        self.x = _process_model(self.x, u, dt)
        self.x[_QUAT] = _quat_normalize(self.x[_QUAT])
        self.P = F @ self.P @ F.T + Q

        return self.x.copy()

    # -- measurement updates ---------------------------------------------

    def _linear_update(self, h_matrix: np.ndarray, z: np.ndarray, r: np.ndarray, gate_threshold: float | None) -> float:
        y = np.atleast_1d(z) - h_matrix @ self.x
        S = h_matrix @ self.P @ h_matrix.T + r
        S_inv = np.linalg.inv(np.atleast_2d(S))

        nis = float(y.T @ S_inv @ y)
        self.last_nis = nis

        if gate_threshold is not None and nis > gate_threshold:
            self.last_update_accepted = False
            return nis

        K = self.P @ h_matrix.T @ S_inv
        self.x = self.x + K @ y
        self.x[_QUAT] = _quat_normalize(self.x[_QUAT])

        identity = np.eye(STATE_DIM)
        r_full = np.atleast_2d(r)
        self.P = (identity - K @ h_matrix) @ self.P @ (identity - K @ h_matrix).T + K @ r_full @ K.T

        self.last_update_accepted = True
        return nis

    def update_gnss(self, z_xy: np.ndarray, gate_threshold: float | None = None) -> float:
        """GNSS horizontal position update [x, y] (north, east). No
        altitude channel here by design - see update_baro()."""
        h_matrix = np.zeros((2, STATE_DIM))
        h_matrix[0, 0] = 1.0
        h_matrix[1, 1] = 1.0
        return self._linear_update(h_matrix, np.asarray(z_xy, dtype=float), self._R_gnss, gate_threshold)

    def update_baro(self, z_altitude: float, gate_threshold: float | None = None) -> float:
        """Barometer altitude update (metres, positive up). Modeled as
        a direct altitude measurement (altitude = -pz in NED-down),
        matching typical flight-stack barometer topics that already
        publish altitude rather than raw pressure - no barometric
        pressure/temperature model is implemented here, deliberately
        (out of scope, adds unvalidated assumptions for no clear
        benefit to this project)."""
        h_matrix = np.zeros((1, STATE_DIM))
        h_matrix[0, 2] = -1.0  # altitude = -pz
        return self._linear_update(h_matrix, np.array([z_altitude]), np.array([[self._R_baro]]), gate_threshold)

    def update_mag_heading(self, mag_body: np.ndarray, gate_threshold: float | None = None) -> float:
        """Tilt-compensated magnetometer heading update.

        Modeled as a HEADING (yaw) measurement, not full 3-axis
        magnetic-field-vector fusion: `mag_body` (raw 3-axis reading)
        is leveled using the filter's current ROLL/PITCH estimate only
        (NOT yaw - yaw is the quantity being measured, so using the
        filter's current yaw to interpret the reading would be
        circular), then reduced to a heading via atan2, matching the
        yaw convention used everywhere else this sprint. World
        magnetic north is assumed to approximate true north
        (declination not modeled). See docs/magnetometer_failure_modes.md
        for why this simplification was chosen and what it does NOT
        protect against (motor/current interference, declination,
        degraded accuracy during aggressive maneuvering when the
        roll/pitch used for leveling is itself stale/wrong).

        Derivation of the atan2 sign: for a level vehicle at yaw psi
        reading a pure-North world field ([1,0,0]), the body-frame
        reading works out to [cos(psi), -sin(psi), 0] (using this
        module's R(q) convention) - so recovering psi from a body
        reading [mx, my, mz] is psi = atan2(-my, mx), not atan2(my, mx).
        Verified in tests/test_ekf_3d.py against a known yaw=90deg case.

        This measurement is nonlinear in the quaternion state (via
        yaw-from-quaternion and the wrap at +-180deg), so - consistent
        with predict()'s approach - its Jacobian is computed
        numerically rather than hand-derived.
        """
        mag_body = np.asarray(mag_body, dtype=float)
        roll, pitch = _roll_pitch_from_quat(self.x[_QUAT])
        q_level = _quat_from_rpy(roll, pitch, 0.0)
        mag_leveled = _quat_rotation_matrix(q_level) @ mag_body
        measured_yaw = math.atan2(-mag_leveled[1], mag_leveled[0])

        def h(xi: np.ndarray) -> np.ndarray:
            return np.array([_yaw_from_quat(xi[_QUAT])])

        h_matrix = _numeric_jacobian(h, self.x)
        predicted_yaw = h(self.x)[0]
        innovation = np.array([_wrap_angle(measured_yaw - predicted_yaw)])

        # _linear_update() computes y = z - H@x directly, which would
        # break angle-wrapping at the +-180deg seam - so it's inlined
        # here with the pre-wrapped innovation instead of z.
        S = h_matrix @ self.P @ h_matrix.T + self._R_mag
        S_inv = np.linalg.inv(np.atleast_2d(S))
        nis = float(innovation.T @ S_inv @ innovation)
        self.last_nis = nis

        if gate_threshold is not None and nis > gate_threshold:
            self.last_update_accepted = False
            return nis

        K = self.P @ h_matrix.T @ S_inv
        self.x = self.x + K @ innovation
        self.x[_QUAT] = _quat_normalize(self.x[_QUAT])

        identity = np.eye(STATE_DIM)
        r_full = np.array([[self._R_mag]])
        self.P = (identity - K @ h_matrix) @ self.P @ (identity - K @ h_matrix).T + K @ r_full @ K.T

        self.last_update_accepted = True
        return nis

    # -- convenience accessors -------------------------------------------

    @property
    def position(self) -> np.ndarray:
        return self.x[_POS].copy()

    @property
    def velocity(self) -> np.ndarray:
        return self.x[_VEL].copy()

    @property
    def accel_bias(self) -> np.ndarray:
        return self.x[_ABIAS].copy()

    @property
    def quaternion(self) -> np.ndarray:
        return self.x[_QUAT].copy()

    @property
    def gyro_bias(self) -> np.ndarray:
        return self.x[_GBIAS].copy()

    @property
    def yaw(self) -> float:
        return _yaw_from_quat(self.x[_QUAT])
