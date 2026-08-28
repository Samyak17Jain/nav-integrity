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

    # IMU fault injection
    if cfg.fault_onset_time is not None and cfg.fault_duration is not None:
        fault_start = float(cfg.fault_onset_time)
        fault_end = fault_start + float(cfg.fault_duration)
        mask = (true_df["t"].values >= fault_start) & (true_df["t"].values < fault_end)

        if cfg.fault_type in ("imu_bias_drift", "mf_dropout_and_imu_drift") and np.count_nonzero(mask) > 0:
            drift = np.linspace(0.0, 1.5, np.count_nonzero(mask))
            ax[mask] = ax[mask] + drift
            ay[mask] = ay[mask] + 0.5 * drift
        elif cfg.fault_type == "mf_noise_and_maneuver" and np.count_nonzero(mask) > 0:
            ax[mask] += rng.normal(0, cfg.imu_accel_noise_std * 3.0, size=np.count_nonzero(mask))
            ay[mask] += rng.normal(0, cfg.imu_accel_noise_std * 3.0, size=np.count_nonzero(mask))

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
    gnss_noise = cfg.gnss_pos_noise_std
    x_noisy = sampled["true_x"].values + rng.normal(0, gnss_noise, size=n)
    y_noisy = sampled["true_y"].values + rng.normal(0, gnss_noise, size=n)

    valid = np.ones(n, dtype=bool)

    if cfg.fault_onset_time is not None and cfg.fault_duration is not None:
        fault_start = float(cfg.fault_onset_time)
        fault_end = fault_start + float(cfg.fault_duration)
        f_mask = (sampled["t"].values >= fault_start) & (sampled["t"].values < fault_end)

        if cfg.fault_type in ("gnss_dropout", "mf_dropout_and_imu_drift"):
            valid[f_mask] = False
        elif cfg.fault_type == "gnss_jump":
            x_noisy[f_mask] += 5.0
            y_noisy[f_mask] += 5.0
        elif cfg.fault_type == "mf_jump_and_delay":
            x_noisy[f_mask] += 5.0
            y_noisy[f_mask] += 5.0
            t_values = sampled["t"].values.copy()
            delays = rng.uniform(0.1, 0.3, size=n)
            t_values[f_mask] += delays[f_mask]
            sampled["t"] = t_values
        elif cfg.fault_type == "gnss_timing_error":
            valid[f_mask] = False
        elif cfg.fault_type == "mf_stale_and_gap":
            # Freeze position coordinates to value at fault start AND drop intermittent samples
            if np.any(f_mask):
                first_idx = np.where(f_mask)[0][0]
                frozen_x = x_noisy[first_idx]
                frozen_y = y_noisy[first_idx]
                x_noisy[f_mask] = frozen_x
                y_noisy[f_mask] = frozen_y
                # Drop every other sample during the fault
                valid_indices = np.where(f_mask)[0]
                valid[valid_indices[::2]] = False
        elif cfg.fault_type == "gnss_timing_jitter":
            t_values = sampled["t"].values.copy()
            jitter = rng.uniform(-0.01, 0.01, size=n)
            t_values[f_mask] += jitter[f_mask]
            sampled["t"] = t_values
        elif cfg.fault_type == "gnss_delay":
            t_values = sampled["t"].values.copy()
            delays = rng.uniform(0.1, 0.3, size=n)
            t_values[f_mask] += delays[f_mask]
            sampled["t"] = t_values
        elif cfg.fault_type == "mf_noise_and_maneuver":
            x_noisy[f_mask] += rng.normal(0, gnss_noise * 3.0, size=np.count_nonzero(f_mask))
            y_noisy[f_mask] += rng.normal(0, gnss_noise * 3.0, size=np.count_nonzero(f_mask))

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
