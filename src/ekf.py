"""
Placeholder EKF - constant-velocity model, position+velocity state.

THIS IS A STUB. Person N (navigation/estimation) owns this file and will
replace/extend it per docs/estimator_design.md. It exists today only so the
full pipeline (simulate -> estimate -> plot) is runnable end to end on day 1.

State vector: [x, y, vx, vy]
Process model: constant velocity + accel noise
Measurement: GNSS position (x, y)
"""

from __future__ import annotations

import numpy as np
import pandas as pd


class SimpleEKF:
    def __init__(self, dt: float, accel_noise_std: float = 0.5, gnss_noise_std: float = 1.5):
        self.dt = dt
        self.x = np.zeros(4)  # x, y, vx, vy
        self.P = np.eye(4) * 10.0

        q = accel_noise_std ** 2
        self.Q = np.diag([q * dt**2, q * dt**2, q, q]) * dt

        r = gnss_noise_std ** 2
        self.R = np.diag([r, r])

        self.F = np.array([
            [1, 0, dt, 0],
            [0, 1, 0, dt],
            [0, 0, 1, 0],
            [0, 0, 0, 1],
        ])
        self.H = np.array([
            [1, 0, 0, 0],
            [0, 1, 0, 0],
        ])

    def predict(self):
        self.x = self.F @ self.x
        self.P = self.F @ self.P @ self.F.T + self.Q

    def update(self, z: np.ndarray) -> float:
        """GNSS position update. Returns normalized innovation (for gating)."""
        y = z - self.H @ self.x
        S = self.H @ self.P @ self.H.T + self.R
        K = self.P @ self.H.T @ np.linalg.inv(S)
        self.x = self.x + K @ y
        self.P = (np.eye(4) - K @ self.H) @ self.P
        # normalized innovation squared (chi-square-ish scalar)
        nis = float(y.T @ np.linalg.inv(S) @ y)
        return nis


def run_estimator(imu_df: pd.DataFrame, gnss_df: pd.DataFrame, dt: float) -> pd.DataFrame:
    """Run the EKF over IMU-rate timeline, applying GNSS updates when available."""
    ekf = SimpleEKF(dt=dt)
    gnss_times = set(np.round(gnss_df["t"].values, 6))
    gnss_lookup = {round(t, 6): (x, y) for t, x, y in zip(gnss_df["t"], gnss_df["x"], gnss_df["y"])}

    results = []
    for t in imu_df["t"].values:
        ekf.predict()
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
            "cov_trace": float(np.trace(ekf.P)),
            "innovation_norm": innovation_norm,
            "state": "TRUSTED",
            "reason": "",
        })

    return pd.DataFrame(results)
