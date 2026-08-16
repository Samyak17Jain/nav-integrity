"""
Synthetic trajectory and sensor simulator.

Generates ground truth + noisy IMU/GNSS measurements for Week 1.
Person 4 (AI/ML) will extend this with fault injection in Week 2 -
keep the API stable so that extension is additive, not a rewrite.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class SimConfig:
    duration_s: float = 60.0
    dt: float = 0.02          # 50 Hz IMU
    gnss_period_s: float = 0.2  # 5 Hz GNSS
    trajectory: str = "constant_velocity"  # or "accelerate_and_stop", "turning_motion", "stationary"
    speed_mps: float = 5.0
    imu_accel_noise_std: float = 0.05   # m/s^2
    gnss_pos_noise_std: float = 1.5     # metres
    seed: int = 42
    fault_type: str = "none"
    fault_onset_time: float | None = None
    fault_duration: float | None = None


def generate_true_trajectory(cfg: SimConfig) -> pd.DataFrame:
    """Ground-truth position/velocity, no noise."""
    t = np.arange(0, cfg.duration_s, cfg.dt)
    n = len(t)

    if cfg.trajectory == "stationary":
        vx = np.zeros(n)
        vy = np.zeros(n)
    elif cfg.trajectory == "accelerate_and_stop":
        vx = np.clip(cfg.speed_mps * (t / 10.0), 0, cfg.speed_mps)
        vx[t > cfg.duration_s - 10] *= np.clip(
            (cfg.duration_s - t[t > cfg.duration_s - 10]) / 10.0, 0, 1
        )
        vy = np.zeros(n)
    elif cfg.trajectory == "turning_motion":
        omega = 0.05  # rad/s
        vx = cfg.speed_mps * np.cos(omega * t)
        vy = cfg.speed_mps * np.sin(omega * t)
    else:  # constant_velocity
        vx = np.full(n, cfg.speed_mps)
        vy = np.zeros(n)

    x = np.concatenate([[0], np.cumsum(vx[:-1] * cfg.dt)])
    y = np.concatenate([[0], np.cumsum(vy[:-1] * cfg.dt)])

    return pd.DataFrame({"t": t, "true_x": x, "true_y": y, "true_vx": vx, "true_vy": vy})


def simulate_imu(true_df: pd.DataFrame, cfg: SimConfig, rng: np.random.Generator) -> pd.DataFrame:
    """Derive noisy accel from true velocity via finite differencing."""
    vx = true_df["true_vx"].values
    vy = true_df["true_vy"].values
    dt = cfg.dt

    ax_true = np.gradient(vx, dt)
    ay_true = np.gradient(vy, dt)

    ax = ax_true + rng.normal(0, cfg.imu_accel_noise_std, size=len(ax_true))
    ay = ay_true + rng.normal(0, cfg.imu_accel_noise_std, size=len(ay_true))

    if cfg.fault_type == "imu_bias_drift" and cfg.fault_onset_time is not None and cfg.fault_duration is not None:
        fault_start = float(cfg.fault_onset_time)
        fault_end = fault_start + float(cfg.fault_duration)
        mask = (true_df["t"].values >= fault_start) & (true_df["t"].values < fault_end)
        drift = np.linspace(0.0, 1.5, np.count_nonzero(mask))
        ax[mask] = ax[mask] + drift
        ay[mask] = ay[mask] + 0.5 * drift

    return pd.DataFrame({"t": true_df["t"].values, "ax": ax, "ay": ay})


def simulate_gnss(true_df: pd.DataFrame, cfg: SimConfig, rng: np.random.Generator) -> pd.DataFrame:
    """Downsample true position to GNSS rate and add noise.

    This simulator owns the realistic sensor timing fault patterns. The integrity
    monitor interprets the resulting valid/fresh fix stream; the EKF remains
    responsible only for the math itself.
    """
    step = max(1, int(round(cfg.gnss_period_s / cfg.dt)))
    sampled = true_df.iloc[::step].copy()

    n = len(sampled)
    x_noisy = sampled["true_x"].values + rng.normal(0, cfg.gnss_pos_noise_std, size=n)
    y_noisy = sampled["true_y"].values + rng.normal(0, cfg.gnss_pos_noise_std, size=n)

    valid = np.ones(n, dtype=bool)
    if cfg.fault_type == "gnss_dropout" and cfg.fault_onset_time is not None and cfg.fault_duration is not None:
        fault_start = float(cfg.fault_onset_time)
        fault_end = fault_start + float(cfg.fault_duration)
        valid[(sampled["t"].values >= fault_start) & (sampled["t"].values < fault_end)] = False
    elif cfg.fault_type == "gnss_jump" and cfg.fault_onset_time is not None and cfg.fault_duration is not None:
        fault_start = float(cfg.fault_onset_time)
        fault_end = fault_start + float(cfg.fault_duration)
        jump_mask = (sampled["t"].values >= fault_start) & (sampled["t"].values < fault_end)
        x_noisy[jump_mask] = x_noisy[jump_mask] + 5.0
        y_noisy[jump_mask] = y_noisy[jump_mask] + 5.0
    elif cfg.fault_type == "gnss_timing_error" and cfg.fault_onset_time is not None and cfg.fault_duration is not None:
        fault_start = float(cfg.fault_onset_time)
        fault_end = fault_start + float(cfg.fault_duration)
        timing_mask = (sampled["t"].values >= fault_start) & (sampled["t"].values < fault_end)

        # Simulate a realistic sensor timing fault: the GNSS receiver reports a
        # valid measurement but with stale timing, so the fix is no longer fresh
        # enough to trust. The monitor is responsible for using this validity
        # flag as a freshness signal rather than assuming packet existence equals
        # validity.
        valid[timing_mask] = False
    elif cfg.fault_type == "gnss_timing_jitter" and cfg.fault_onset_time is not None and cfg.fault_duration is not None:
        fault_start = float(cfg.fault_onset_time)
        fault_end = fault_start + float(cfg.fault_duration)
        jitter_mask = (sampled["t"].values >= fault_start) & (sampled["t"].values < fault_end)

        # Add small timestamp jitter during the fault window (±10 ms)
        t_values = sampled["t"].values.copy()
        jitter = rng.uniform(-0.01, 0.01, size=n)
        t_values[jitter_mask] += jitter[jitter_mask]
        sampled["t"] = t_values
    elif cfg.fault_type == "gnss_delay" and cfg.fault_onset_time is not None and cfg.fault_duration is not None:
        fault_start = float(cfg.fault_onset_time)
        fault_end = fault_start + float(cfg.fault_duration)
        delay_mask = (sampled["t"].values >= fault_start) & (sampled["t"].values < fault_end)

        # Add measurement arrival delay (100-300 ms) but preserve measurement timestamp
        # This simulates delayed processing in the GNSS receiver pipeline
        t_values = sampled["t"].values.copy()
        delays = rng.uniform(0.1, 0.3, size=n)
        t_values[delay_mask] += delays[delay_mask]
        sampled["t"] = t_values

    return pd.DataFrame({
        "t": sampled["t"].values,
        "x": x_noisy,
        "y": y_noisy,
        "valid": valid,
        "hdop": 1.0,
        "sat_count": 12,
    })


def run_simulation(cfg: SimConfig):
    """Returns (true_df, imu_df, gnss_df)."""
    rng = np.random.default_rng(cfg.seed)
    true_df = generate_true_trajectory(cfg)
    imu_df = simulate_imu(true_df, cfg, rng)
    gnss_df = simulate_gnss(true_df, cfg, rng)
    return true_df, imu_df, gnss_df
