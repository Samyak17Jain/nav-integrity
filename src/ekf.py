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

    def predict(self, a_measured: np.ndarray, dt: float | None = None) -> np.ndarray:
        """Propagate state and covariance using a raw (bias-uncorrected)
        accel reading [ax, ay]."""
        dt = self.dt if dt is None else dt
        a_measured = np.asarray(a_measured, dtype=float)
        F, B = self._F_B(dt)
        self.x = F @ self.x + B @ a_measured
        self.P = F @ self.P @ F.T + self.Q
        return self.x.copy()

    def update(self, z: np.ndarray, gate_threshold: float | None = None) -> float:
        """GNSS position update [x, y]. Returns normalized innovation
        squared (NIS) -- same return contract as the Week 0 placeholder,
        unchanged so existing callers/tests are unaffected.

        gate_threshold : optional chi-square NIS threshold for measurement
            gating (Week 2). When None (default), behavior is identical to
            before -- every reading is accepted, matching Week 1. When set,
            a reading whose NIS exceeds the threshold is treated as an
            outlier: the correction is skipped (x, P left untouched) so a
            single bad GNSS fix can't yank the state off course.

            For a 2D position measurement (2 DOF), 5.991 is the chi-square
            critical value at 95% confidence -- readings this unlikely
            under the filter's own uncertainty are rejected rather than
            blended in.

        Sets self.last_nis and self.last_update_accepted as a side effect,
        for callers (run_estimator) that need the accept/reject outcome
        without changing this method's return type.
        """
        z = np.asarray(z, dtype=float)
        y = z - self.H @ self.x
        S = self.H @ self.P @ self.H.T + self.R
        S_inv = np.linalg.inv(S)
        nis = float(y.T @ S_inv @ y)

        self.last_nis = nis

        if gate_threshold is not None and nis > gate_threshold:
            # Reject: leave x, P unchanged. Uncertainty still grows on the
            # next predict() as normal -- we're not pretending this GNSS
            # fix didn't happen for free, just declining to trust it.
            self.last_update_accepted = False
            return nis

        K = self.P @ self.H.T @ S_inv
        self.x = self.x + K @ y
        identity = np.eye(6)
        self.P = (identity - K @ self.H) @ self.P @ (identity - K @ self.H).T + K @ self.R @ K.T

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
) -> pd.DataFrame:
    """Run the EKF over the IMU-rate timeline, applying GNSS updates when
    available. Signature-compatible with the Week 0 SimpleEKF placeholder,
    so src/runner.py calls this with no changes required -- gate_threshold
    is a new keyword with a default, not a required positional change.

    The noise-std kwargs default to the "healthy" scenario's values in
    SimConfig; pass explicit values matching a scenario's actual
    configured noise if running something else (Week 2 fault scenarios
    will need this, since fault injection generally changes the effective
    noise/bias profile).

    gate_threshold : chi-square NIS threshold for measurement gating (Week
        2). Defaults to None (gating OFF), reproducing exact Week 1
        behavior -- every GNSS reading accepted unconditionally. This is
        deliberate, not a placeholder: gating on by default broke the
        healthy-scenario error targets, because the cold-start transient
        (filter starts at v=0, true trajectory starts at 5 m/s) produces
        large, *legitimate* innovations early on -- exactly the
        corrections the filter needs most. A naive threshold rejects
        those as "outliers" and the filter takes even longer to converge.
        Pass CHI2_95_2DOF (or another explicit threshold) for scenarios
        that actually test gating against a genuine bad-GNSS fault, not
        as a default for every run.

    state / reason columns: this file only protects the filter's own
    math -- gating still rejects a bad GNSS reading from corrupting x/P
    when gate_threshold is set. It does NOT decide the trust label
    anymore. state/reason are emitted as a neutral "TRUSTED"/"" default
    and are expected to be overwritten by
    src.integrity_monitor.apply_monitor_state(estimate_df, gnss_df),
    which is the single source of truth for trust state (timeout-window
    GNSS liveness + NIS thresholds -- see that module). ekf.py deciding
    state independently, alongside integrity_monitor.py, was flagged as
    a two-writers-one-column risk and removed for that reason.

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
            innovation_norm = ekf.update(np.array([x, y]), gate_threshold=gate_threshold)
            # ekf.last_update_accepted is still available here (e.g. for
            # debugging/logging) but is deliberately not translated into
            # state/reason -- that decision belongs to integrity_monitor.py.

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
            "state": "TRUSTED",   # placeholder -- overwritten by
                                   # integrity_monitor.apply_monitor_state()
            "reason": "",          # in the pipeline; not decided here.
        })

    return pd.DataFrame(results)
