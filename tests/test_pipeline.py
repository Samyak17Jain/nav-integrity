import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np

from src.simulator import SimConfig, run_simulation
from src.ekf import run_estimator
from src.metrics import compute_error_metrics


def test_simulation_generates_expected_shapes():
    cfg = SimConfig(duration_s=10.0, dt=0.02, gnss_period_s=0.2)
    true_df, imu_df, gnss_df = run_simulation(cfg)

    assert len(true_df) == len(imu_df)
    assert len(gnss_df) == pytest_approx_len(cfg)
    assert set(["t", "true_x", "true_y", "true_vx", "true_vy"]).issubset(true_df.columns)


def pytest_approx_len(cfg):
    return int(round(cfg.duration_s / cfg.gnss_period_s))


def test_estimator_runs_and_tracks_constant_velocity():
    cfg = SimConfig(duration_s=30.0, dt=0.02, gnss_period_s=0.2, trajectory="constant_velocity", speed_mps=5.0)
    true_df, imu_df, gnss_df = run_simulation(cfg)
    estimate_df = run_estimator(imu_df, gnss_df, dt=cfg.dt)

    assert len(estimate_df) == len(imu_df)

    metrics = compute_error_metrics(true_df, estimate_df)
    # after convergence, healthy constant-velocity case should track within a few metres
    assert metrics["rmse_pos_m"] < 5.0, f"RMSE too high: {metrics['rmse_pos_m']}"


def test_estimator_is_reproducible_with_fixed_seed():
    cfg = SimConfig(duration_s=10.0, dt=0.02, seed=123)
    true1, imu1, gnss1 = run_simulation(cfg)
    true2, imu2, gnss2 = run_simulation(cfg)

    np.testing.assert_array_almost_equal(imu1["ax"].values, imu2["ax"].values)
    np.testing.assert_array_almost_equal(gnss1["x"].values, gnss2["x"].values)
