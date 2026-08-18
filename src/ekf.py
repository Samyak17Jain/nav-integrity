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

# Chi-square critical value, 2 degrees of freedom (2D position measurement),
# 95% confidence. Used as the default measurement-gating threshold in
# run_estimator() -- a GNSS reading whose NIS exceeds this is rejected as
# an outlier rather than blended into the state. See EKF.update() docstring.
CHI2_95_2DOF = 5.991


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

        # Set by update() as a side effect -- lets run_estimator() see the
        # accept/reject outcome of gating without changing update()'s
        # return type. None until the first update() call.
        self.last_nis: float | None = None
        self.last_update_accepted: bool | None = None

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

    def predict(
        self,
        a_measured: np.ndarray,
        dt: float | None = None,
    ) -> np.ndarray:
        """Propagate state and covariance using a raw (bias-uncorrected)
        accel reading [ax, ay]."""
        dt = self.dt if dt is None else dt
        a_measured = np.asarray(a_measured, dtype=float)

        F, B = self._F_B(dt)

        self.x = F @ self.x + B @ a_measured
        self.P = F @ self.P @ F.T + self.Q

        return self.x.copy()

    def update(
        self,
        z: np.ndarray,
        gate_threshold: float | None = None,
    ) -> float:
        """GNSS position update [x, y]. Returns normalized innovation
        squared (NIS).

        gate_threshold : optional chi-square NIS threshold for measurement
            gating. When set, a reading whose NIS exceeds the threshold is
            rejected and the state/covariance are left unchanged.
        """
        z = np.asarray(z, dtype=float)

        y = z - self.H @ self.x
        S = self.H @ self.P @ self.H.T + self.R
        S_inv = np.linalg.inv(S)

        nis = float(y.T @ S_inv @ y)

        self.last_nis = nis

        if gate_threshold is not None and nis > gate_threshold:
            self.last_update_accepted = False
            return nis

        K = self.P @ self.H.T @ S_inv

        self.x = self.x + K @ y

        identity = np.eye(6)

        self.P = (
            (identity - K @ self.H)
            @ self.P
            @ (identity - K @ self.H).T
            + K @ self.R @ K.T
        )

        self.last_update_accepted = True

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
    gate_threshold: float | None = None,
    gnss_match_tolerance: float | None = None,
) -> pd.DataFrame:
    """Run the EKF over the IMU-rate timeline.

    GNSS measurements are matched to the nearest IMU timestamp using
    pandas.merge_asof(). This is necessary for real PX4 data because the
    IMU and GNSS streams run at different rates and their timestamps will
    generally not be exactly equal.

    Parameters
    ----------
    imu_df : DataFrame
        Must contain t, ax, ay.

    gnss_df : DataFrame
        Must contain t, x, y.

    dt : float
        Nominal IMU timestep in seconds.

    gnss_match_tolerance : float, optional
        Maximum allowed absolute timestamp difference between a GNSS
        measurement and an IMU sample.

        Defaults to dt / 2. This means a GNSS measurement is matched to
        whichever IMU sample is closest, provided that sample is within
        half an IMU period.

        On synthetic data, where timestamps share the same grid, this
        reproduces the old exact-match behavior.

        On real PX4 data, IMU and GNSS timestamps are independent, so
        nearest-neighbor matching is required.

    state / reason:
        ekf.py does not decide the integrity state. These columns are
        neutral placeholders and are expected to be overwritten by
        src.integrity_monitor.apply_monitor_state().
    """

    ekf = EKF(
        dt=dt,
        accel_noise_std=accel_noise_std,
        gnss_noise_std=gnss_noise_std,
        bias_noise_std=bias_noise_std,
    )

    if gnss_match_tolerance is None:
        gnss_match_tolerance = dt / 2

    # -----------------------------------------------------------------
    # GNSS -> IMU timestamp matching
    # -----------------------------------------------------------------
    #
    # Keep the original IMU row number so that after merge_asof() we can
    # directly identify which IMU iteration should receive each GNSS
    # update.
    #
    # This avoids exact floating-point timestamp equality, which is not
    # valid for independent real sensor clocks.
    # -----------------------------------------------------------------

    imu_sorted = imu_df.reset_index(drop=True)

    imu_key_df = pd.DataFrame({
        "t": imu_sorted["t"].to_numpy(),
        "imu_row": imu_sorted.index.to_numpy(),
    }).sort_values("t")

    gnss_sorted = gnss_df.sort_values("t").reset_index(drop=True)

    matched = pd.merge_asof(
        gnss_sorted,
        imu_key_df,
        on="t",
        direction="nearest",
        tolerance=gnss_match_tolerance,
    )

    # GNSS measurements for which no IMU sample exists within tolerance
    # are not used.
    matched = matched.dropna(subset=["imu_row"]).copy()

    if not matched.empty:
        # Calculate the actual time difference between the matched GNSS
        # sample and IMU sample.
        imu_times = (
            imu_key_df
            .set_index("imu_row")["t"]
            .reindex(matched["imu_row"].astype(int))
            .to_numpy()
        )

        matched["dt_abs"] = np.abs(matched["t"].to_numpy() - imu_times)

        # If multiple GNSS readings map to the same IMU row, keep only the
        # closest GNSS reading.
        matched = (
            matched
            .sort_values("dt_abs")
            .drop_duplicates(subset="imu_row", keep="first")
        )

    # Map IMU row -> GNSS position.
    gnss_lookup = {
        int(row.imu_row): (row.x, row.y)
        for row in matched.itertuples()
    }

    # -----------------------------------------------------------------
    # EKF loop
    # -----------------------------------------------------------------

    results = []

    for i, (t, ax, ay) in enumerate(
        zip(
            imu_df["t"].values,
            imu_df["ax"].values,
            imu_df["ay"].values,
        )
    ):
        ekf.predict(np.array([ax, ay]))

        innovation_norm = np.nan

        if i in gnss_lookup:
            x, y = gnss_lookup[i]

            innovation_norm = ekf.update(
                np.array([x, y]),
                gate_threshold=gate_threshold,
            )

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
