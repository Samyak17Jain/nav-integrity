"""
Extended Kalman Filter for 2D navigation: position, velocity, and
accelerometer bias.

Replaces the Week 0 `SimpleEKF` placeholder. The external contract used by
src/runner.py -- run_estimator(imu_df, gnss_df, dt) -> DataFrame -- is
unchanged, so runner.py, experiments/run_healthy_case.py, and the
save_experiment/plot_experiment pipeline all work with this file dropped in
with no other edits.

State vector (2D, Week 1):
    x = [px, py, vx, vy, bax, bay]^T
        px, py   - position, local NED frame, metres (x=north, y=east)
        vx, vy   - velocity, same frame, m/s
        bax, bay - accelerometer bias, m/s^2

Frame: NED (x=north, y=east, z=down once altitude is added), matching
src/data_io.py's schema. Only x/y are in play in this 2D-only model, so
today the ENU-vs-NED choice only affects axis labeling; it becomes
load-bearing once pz/vz and gravity compensation are added, since NED's z
points down (opposite ENU's up) -- see docs/estimator_design.md section 6.

Frame assumption (Week 1 simplification): IMU accel is treated as already
expressed in the world/NED frame. src/data_io.py documents IMU accel as
body-frame; because there is no orientation in the state yet, body frame
and world frame are implicitly treated as identical. This is fine as long
as the platform doesn't rotate. See docs/estimator_design.md, "3D and
orientation upgrade path", for what changes once that assumption breaks.

Process model per IMU step (dt seconds, raw accel measurement a_meas):
    a_true   = a_meas - b_a
    v_{k+1}  = v_k + a_true * dt
    p_{k+1}  = p_k + v_k * dt + 0.5 * a_true * dt^2
    b_{k+1}  = b_k                       (random walk, via process noise Q)

This state is linear in its own dynamics (no rotation to make it
nonlinear), so the implementation below is a linear Kalman filter. It
becomes a true EKF once orientation is added and body->world rotation
enters the model -- see the design doc.

Measurement model (GNSS, position only):
    z_k = H x_k + v_k,   v_k ~ N(0, R)
"""

from __future__ import annotations

import numpy as np
import pandas as pd


class EKF:
    def __init__(
        self,
        dt: float,
        accel_noise_std: float = 0.05,
        gnss_noise_std: float = 1.5,
        bias_noise_std: float = 0.01,
        x0: np.ndarray | None = None,
        P0: np.ndarray | None = None,
    ):
        """
        Parameters
        ----------
        dt : float
            Nominal IMU time step (s).
        accel_noise_std : float
            Std of IMU accel noise (m/s^2). Drives process noise on
            velocity/position. Default matches SimConfig.imu_accel_noise_std
            for the "healthy" scenario -- pass the scenario's actual value
            if simulating a different noise profile.
        gnss_noise_std : float
            Std of GNSS position noise (m). Default matches
            SimConfig.gnss_pos_noise_std for the "healthy" scenario.
        bias_noise_std : float
            Std of accelerometer bias random walk (m/s^2, scaled by
            sqrt(dt) internally). Governs how quickly the filter lets its
            bias estimate move -- kept small since bias should drift slowly.
        x0, P0 : optional initial state / covariance overrides.
        """
        self.dt = dt
        self.x = np.zeros(6) if x0 is None else np.asarray(x0, dtype=float).copy()
        self.P = (
            np.diag([5.0, 5.0, 2.0, 2.0, 0.5, 0.5])
            if P0 is None
            else np.asarray(P0, dtype=float).copy()
        )

        qp = (0.5 * accel_noise_std * dt**2) ** 2
        qv = (accel_noise_std * dt) ** 2
        qb = (bias_noise_std**2) * dt
        self.Q = np.diag([qp, qp, qv, qv, qb, qb])

        r = gnss_noise_std**2
        self.R = np.diag([r, r])

        self.H = np.array([
            [1, 0, 0, 0, 0, 0],
            [0, 1, 0, 0, 0, 0],
        ])

    def _F_B(self, dt: float):
        """State transition F and control matrix B such that
        x_{k+1} = F x_k + B a_meas_k."""
        F = np.array([
            [1, 0, dt, 0, -0.5 * dt**2, 0],
            [0, 1, 0, dt, 0, -0.5 * dt**2],
            [0, 0, 1, 0, -dt, 0],
            [0, 0, 0, 1, 0, -dt],
            [0, 0, 0, 0, 1, 0],
            [0, 0, 0, 0, 0, 1],
        ])
        B = np.array([
            [0.5 * dt**2, 0],
            [0, 0.5 * dt**2],
            [dt, 0],
            [0, dt],
            [0, 0],
            [0, 0],
        ])
        return F, B

    def predict(self, a_measured: np.ndarray, dt: float | None = None) -> np.ndarray:
        """Propagate state and covariance using a raw (bias-uncorrected)
        accel reading [ax, ay]."""
        dt = self.dt if dt is None else dt
        a_measured = np.asarray(a_measured, dtype=float)
        F, B = self._F_B(dt)
        self.x = F @ self.x + B @ a_measured
        self.P = F @ self.P @ F.T + self.Q
        return self.x.copy()

    def update(self, z: np.ndarray) -> float:
        """GNSS position update [x, y]. Returns normalized innovation
        squared (NIS) -- same return contract as the Week 0 placeholder,
        kept for Week 2 fault-gating logic downstream."""
        z = np.asarray(z, dtype=float)
        y = z - self.H @ self.x
        S = self.H @ self.P @ self.H.T + self.R
        K = self.P @ self.H.T @ np.linalg.inv(S)

        self.x = self.x + K @ y
        identity = np.eye(6)
        self.P = (identity - K @ self.H) @ self.P @ (identity - K @ self.H).T + K @ self.R @ K.T

        nis = float(y.T @ np.linalg.inv(S) @ y)
        return nis

    @property
    def position(self) -> np.ndarray:
        return self.x[0:2].copy()

    @property
    def velocity(self) -> np.ndarray:
        return self.x[2:4].copy()

    @property
    def bias(self) -> np.ndarray:
        return self.x[4:6].copy()


def run_estimator(
    imu_df: pd.DataFrame,
    gnss_df: pd.DataFrame,
    dt: float,
    accel_noise_std: float = 0.05,
    gnss_noise_std: float = 1.5,
    bias_noise_std: float = 0.01,
) -> pd.DataFrame:
    """Run the EKF over the IMU-rate timeline, applying GNSS updates when
    available. Signature-compatible with the Week 0 SimpleEKF placeholder,
    so src/runner.py calls this with no changes required.

    The noise-std kwargs default to the "healthy" scenario's values in
    SimConfig; pass explicit values matching a scenario's actual
    configured noise if running something else (Week 2 fault scenarios
    will need this, since fault injection generally changes the effective
    noise/bias profile).

    Adds est_bax / est_bay columns beyond the EstimateResult schema in
    data_io.py -- extra columns are ignored by anything that reads only
    est_x/est_y/est_vx/est_vy, so this is additive and doesn't break the
    save/load contract.
    """
    ekf = EKF(
        dt=dt,
        accel_noise_std=accel_noise_std,
        gnss_noise_std=gnss_noise_std,
        bias_noise_std=bias_noise_std,
    )

    gnss_times = set(np.round(gnss_df["t"].values, 6))
    gnss_lookup = {
        round(t, 6): (x, y) for t, x, y in zip(gnss_df["t"], gnss_df["x"], gnss_df["y"])
    }

    results = []
    for t, ax, ay in zip(imu_df["t"].values, imu_df["ax"].values, imu_df["ay"].values):
        ekf.predict(np.array([ax, ay]))

        innovation_norm = np.nan
        t_key = round(t, 6)
        if t_key in gnss_times:
            x, y = gnss_lookup[t_key]
            innovation_norm = ekf.update(np.array([x, y]))

        results.append({
            "t": t,
            "est_x": ekf.x[0],
            "est_y": ekf.x[1],
            "est_vx": ekf.x[2],
            "est_vy": ekf.x[3],
            "est_bax": ekf.x[4],
            "est_bay": ekf.x[5],
            "cov_trace": float(np.trace(ekf.P)),
            "innovation_norm": innovation_norm,
            "state": "TRUSTED",
            "reason": "",
        })

    return pd.DataFrame(results)
