"""
Tests for src/ekf.py.

Two layers:
  1. Unit tests on the EKF class itself (propagation math, bias handling,
     covariance behavior) -- fast, no simulator involved.
  2. Integration test against the "healthy" scenario end to end (simulate ->
     estimate -> compute_error_metrics), checking error stays within target
     on the no-fault baseline case. This is the Week 1 "ground-truth-vs-
     estimate error within target on the healthy case" deliverable.

Run with: pytest tests/test_ekf.py -v
"""

from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.ekf import EKF, run_estimator
from src.metrics import compute_error_metrics
from src.simulator import (
    SimConfig,
    generate_true_trajectory,
    run_simulation,
    simulate_gnss,
)

DEFAULT_ACCEL_NOISE_STD = 0.05
DEFAULT_GNSS_NOISE_STD = 1.5


def make_filter(dt=0.02, x0=None, P0=None):
    return EKF(
        dt=dt,
        accel_noise_std=DEFAULT_ACCEL_NOISE_STD,
        gnss_noise_std=DEFAULT_GNSS_NOISE_STD,
        x0=x0,
        P0=P0,
    )


# ---------------------------------------------------------------------
# Unit tests: EKF class
# ---------------------------------------------------------------------

def test_zero_noise_constant_acceleration_matches_analytic():
    """With zero bias and a constant known acceleration, predict() should
    match the closed-form kinematics equation exactly."""
    dt = 0.02
    a = np.array([1.0, 0.5])

    ekf = make_filter(dt=dt, x0=np.zeros(6))

    n_steps = 100

    for _ in range(n_steps):
        ekf.predict(a)

    t = n_steps * dt

    np.testing.assert_allclose(
        ekf.velocity,
        a * t,
        atol=1e-9,
    )

    np.testing.assert_allclose(
        ekf.position,
        0.5 * a * t**2,
        atol=1e-9,
    )


def test_bias_is_removed_from_propagation():
    """If the true bias is known and baked into x0, propagating with a
    biased measurement should reproduce true (unbiased) motion."""
    dt = 0.02

    true_bias = np.array([0.2, -0.1])
    true_accel = np.array([1.0, 1.0])
    measured_accel = true_accel + true_bias

    ekf = make_filter(
        dt=dt,
        x0=np.array([0, 0, 0, 0, *true_bias]),
    )

    n_steps = 50

    for _ in range(n_steps):
        ekf.predict(measured_accel)

    t = n_steps * dt

    np.testing.assert_allclose(
        ekf.velocity,
        true_accel * t,
        atol=1e-6,
    )

    np.testing.assert_allclose(
        ekf.position,
        0.5 * true_accel * t**2,
        atol=1e-6,
    )


def test_bias_estimate_converges_with_gnss_corrections():
    """A stationary object with a biased IMU: repeated GNSS fixes at the
    true (fixed) position should pull the estimated bias toward truth."""
    rng = np.random.default_rng(42)

    dt = 0.02

    true_bias = np.array([0.15, -0.08])
    true_pos = np.array([0.0, 0.0])

    ekf = make_filter(
        dt=dt,
        x0=np.zeros(6),
    )

    n_steps = 2000
    gnss_every = 10

    for k in range(n_steps):
        measured_accel = (
            true_bias
            + rng.normal(0, 0.01, size=2)
        )

        ekf.predict(measured_accel)

        if k % gnss_every == 0:
            gnss_reading = (
                true_pos
                + rng.normal(
                    0,
                    DEFAULT_GNSS_NOISE_STD,
                    size=2,
                )
            )

            ekf.update(gnss_reading)

    error = np.abs(ekf.bias - true_bias)

    assert np.all(error < 0.05), (
        f"bias did not converge, error={error}"
    )


def test_covariance_shrinks_after_update():
    ekf = make_filter()

    ekf.predict(np.array([0.1, 0.1]))

    trace_before = np.trace(ekf.P)

    ekf.update(np.array([0.05, 0.05]))

    trace_after = np.trace(ekf.P)

    assert trace_after < trace_before


def test_state_and_covariance_shapes_are_preserved():
    ekf = make_filter()

    for i in range(10):
        ekf.predict(np.array([0.0, 0.0]))

        if i % 3 == 0:
            ekf.update(np.array([0.0, 0.0]))

        assert ekf.x.shape == (6,)
        assert ekf.P.shape == (6, 6)


def test_update_returns_finite_nis():
    ekf = make_filter()

    ekf.predict(np.array([0.0, 0.0]))

    nis = ekf.update(np.array([1.0, 1.0]))

    assert np.isfinite(nis)
    assert nis >= 0


def test_simulate_gnss_timing_error_marks_fix_stale_during_fault_window():
    cfg = SimConfig(
        duration_s=2.0,
        dt=0.02,
        gnss_period_s=0.2,
        trajectory="constant_velocity",
        speed_mps=5.0,
        seed=42,
        fault_type="gnss_timing_error",
        fault_onset_time=0.6,
        fault_duration=0.8,
    )

    true_df = generate_true_trajectory(cfg)

    rng = np.random.default_rng(cfg.seed)

    gnss_df = simulate_gnss(
        true_df,
        cfg,
        rng,
    )

    fault_rows = gnss_df[
        (gnss_df["t"] >= 0.6)
        & (gnss_df["t"] < 1.4)
    ]

    assert not fault_rows.empty

    assert bool(fault_rows["valid"].all()) is False

    assert (
        gnss_df["t"].diff().dropna() > 0.0
    ).all()


# ---------------------------------------------------------------------
# Week 3: independent IMU/GNSS timestamp matching
# ---------------------------------------------------------------------

def test_run_estimator_matches_gnss_on_independent_clock():
    """Real PX4 data: IMU and GNSS timestamps generally do not exactly
    coincide.

    The old implementation used exact timestamp equality:

        if t_key in gnss_times:

    That would silently produce zero GNSS updates when the two sensor
    streams use independent clocks.

    This test offsets every GNSS timestamp by 6 ms. Since the IMU period
    is 20 ms, the offset is smaller than dt/2 and should therefore be
    matched to the nearest IMU sample by merge_asof().
    """
    cfg = SimConfig(
        duration_s=10.0,
        dt=0.02,
        gnss_period_s=0.2,
        trajectory="constant_velocity",
        speed_mps=5.0,
        seed=3,
    )

    true_df, imu_df, gnss_df = run_simulation(cfg)

    # Simulate an independent GNSS clock.
    #
    # 6 ms offset:
    #     0.006 < dt/2 = 0.010
    #
    # Therefore every GNSS sample should still have a nearby IMU sample.
    offset_gnss_df = gnss_df.copy()

    offset_gnss_df["t"] = (
        offset_gnss_df["t"] + 0.006
    )

    result = run_estimator(
        imu_df,
        offset_gnss_df,
        dt=cfg.dt,
        accel_noise_std=cfg.imu_accel_noise_std,
        gnss_noise_std=cfg.gnss_pos_noise_std,
    )

    n_updates = result["innovation_norm"].notna().sum()

    # The old exact timestamp implementation would produce zero updates.
    #
    # With nearest-neighbor matching, we expect almost every GNSS sample
    # to produce an update. We allow two missing samples at the boundaries.
    assert n_updates >= len(offset_gnss_df) - 2, (
        f"only {n_updates}/{len(offset_gnss_df)} GNSS readings matched — "
        "nearest-neighbor timestamp matching is not working"
    )


# ---------------------------------------------------------------------
# Integration test: run_estimator against the healthy scenario
# ---------------------------------------------------------------------

@pytest.fixture(scope="module")
def healthy_run():
    """Simulate the healthy scenario and run the real estimator over it.

    Same SimConfig as src/runner.py's
    AVAILABLE_SCENARIOS['healthy'].
    """
    cfg = SimConfig(
        duration_s=60.0,
        dt=0.02,
        gnss_period_s=0.2,
        trajectory="constant_velocity",
        speed_mps=5.0,
        seed=42,
    )

    true_df, imu_df, gnss_df = run_simulation(cfg)

    raw_df = pd.merge(
        true_df,
        imu_df,
        on="t",
        how="inner",
    )

    estimate_df = run_estimator(
        imu_df,
        gnss_df,
        dt=cfg.dt,
        accel_noise_std=cfg.imu_accel_noise_std,
        gnss_noise_std=cfg.gnss_pos_noise_std,
    )

    metrics = compute_error_metrics(
        raw_df,
        estimate_df,
    )

    return raw_df, estimate_df, metrics, cfg


def test_run_estimator_output_shape(healthy_run):
    raw_df, estimate_df, metrics, cfg = healthy_run

    expected_rows = len(raw_df)

    assert len(estimate_df) == expected_rows

    for col in [
        "est_x",
        "est_y",
        "est_vx",
        "est_vy",
        "est_bax",
        "est_bay",
    ]:
        assert col in estimate_df.columns


def test_position_error_within_target_healthy_case(healthy_run):
    """RMSE position error over the full 60s run must beat raw GNSS noise
    (1.5 m std) by a solid margin."""
    _, _, metrics, _ = healthy_run

    assert metrics["rmse_pos_m"] < 1.0, metrics
    assert metrics["max_pos_error_m"] < 4.0, metrics


def test_velocity_error_converges_after_warmup(healthy_run):
    """Velocity starts at 0 in the state but the true trajectory starts at
    5 m/s. GNSS only measures position, so velocity is corrected indirectly
    and takes a few seconds to converge."""
    raw_df, estimate_df, _, cfg = healthy_run

    merged = pd.merge(
        raw_df,
        estimate_df,
        on="t",
        how="inner",
    )

    steady = merged[merged["t"] > 10.0]

    vel_err = np.sqrt(
        (steady["true_vx"] - steady["est_vx"]) ** 2
        + (steady["true_vy"] - steady["est_vy"]) ** 2
    )

    rmse_vel = float(
        np.sqrt(np.mean(vel_err**2))
    )

    max_vel = float(
        np.max(vel_err)
    )

    assert rmse_vel < 0.3, (
        f"steady-state velocity RMSE too high: {rmse_vel}"
    )

    assert max_vel < 1.0, (
        f"steady-state velocity max error too high: {max_vel}"
    )


def test_bias_stays_near_zero_on_healthy_case(healthy_run):
    """The healthy scenario injects no true accel bias, so the estimated
    bias should stay small."""
    _, estimate_df, _, _ = healthy_run

    final_bias = (
        estimate_df[
            ["est_bax", "est_bay"]
        ]
        .iloc[-1]
        .values
    )

    assert np.all(
        np.abs(final_bias) < 0.5
    ), f"bias drifted: {final_bias}"


# ---------------------------------------------------------------------
# Week 2: measurement gating
# ---------------------------------------------------------------------

def test_update_gating_rejects_outlier_reading():
    """A wildly inconsistent GNSS reading should be rejected when
    measurement gating is enabled."""
    ekf = make_filter()

    ekf.predict(np.array([0.0, 0.0]))

    x_before = ekf.x.copy()

    outlier = np.array([1000.0, 1000.0])

    nis = ekf.update(
        outlier,
        gate_threshold=5.991,
    )

    assert ekf.last_update_accepted is False
    assert nis > 5.991

    np.testing.assert_array_equal(
        ekf.x,
        x_before,
    )


def test_update_gating_accepts_plausible_reading():
    """A plausible GNSS reading should be accepted when gating is enabled."""
    ekf = make_filter()

    ekf.predict(np.array([0.0, 0.0]))

    plausible = np.array([0.5, -0.5])

    nis = ekf.update(
        plausible,
        gate_threshold=5.991,
    )

    assert ekf.last_update_accepted is True
    assert nis <= 5.991


def test_update_without_gate_threshold_always_accepts():
    """Without a gate threshold, even a wild outlier is accepted."""
    ekf = make_filter()

    ekf.predict(np.array([0.0, 0.0]))

    x_before = ekf.x.copy()

    outlier = np.array([1000.0, 1000.0])

    ekf.update(outlier)

    assert ekf.last_update_accepted is True
    assert not np.allclose(
        ekf.x,
        x_before,
    )


def test_run_estimator_gating_protects_against_injected_bad_fix():
    """With gating enabled, a corrupted GNSS reading should not blow up
    the estimate."""
    cfg = SimConfig(
        duration_s=10.0,
        dt=0.02,
        gnss_period_s=0.2,
        trajectory="constant_velocity",
        speed_mps=5.0,
        seed=7,
    )

    true_df, imu_df, gnss_df = run_simulation(cfg)

    bad_gnss_df = gnss_df.copy()

    mid_idx = len(bad_gnss_df) // 2

    bad_gnss_df.loc[
        bad_gnss_df.index[mid_idx],
        "x",
    ] += 500.0

    bad_gnss_df.loc[
        bad_gnss_df.index[mid_idx],
        "y",
    ] += 500.0

    corrupted_t = (
        bad_gnss_df.iloc[mid_idx]["t"]
    )

    common_kwargs = dict(
        dt=cfg.dt,
        accel_noise_std=cfg.imu_accel_noise_std,
        gnss_noise_std=cfg.gnss_pos_noise_std,
    )

    gated_df = run_estimator(
        imu_df,
        bad_gnss_df,
        gate_threshold=5.991,
        **common_kwargs,
    )

    ungated_df = run_estimator(
        imu_df,
        bad_gnss_df,
        gate_threshold=None,
        **common_kwargs,
    )

    gated_row = (
        gated_df[
            np.isclose(
                gated_df["t"],
                corrupted_t,
            )
        ]
        .iloc[0]
    )

    ungated_row = (
        ungated_df[
            np.isclose(
                ungated_df["t"],
                corrupted_t,
            )
        ]
        .iloc[0]
    )

    true_row = (
        true_df[
            np.isclose(
                true_df["t"],
                corrupted_t,
            )
        ]
        .iloc[0]
    )

    gated_err = np.hypot(
        gated_row["est_x"] - true_row["true_x"],
        gated_row["est_y"] - true_row["true_y"],
    )

    ungated_err = np.hypot(
        ungated_row["est_x"] - true_row["true_x"],
        ungated_row["est_y"] - true_row["true_y"],
    )

    assert ungated_err > 50

    assert gated_row["state"] == "TRUSTED"
    assert gated_row["reason"] == ""

    assert gated_err < 5.0
    assert gated_err < ungated_err / 10
