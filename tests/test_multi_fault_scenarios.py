import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.ekf import run_estimator
from src.integrity_monitor import apply_monitor_state
from src.runner import AVAILABLE_SCENARIOS
from src.simulator import run_simulation


def test_multi_fault_scenarios_registered():
    expected_mf = [
        "mf_dropout_and_imu_drift",
        "mf_jump_and_delay",
        "mf_stale_and_gap",
        "mf_noise_and_maneuver",
    ]
    for name in expected_mf:
        assert name in AVAILABLE_SCENARIOS
        sc = AVAILABLE_SCENARIOS[name]
        assert sc.metadata["fault"]["type"] == name
        assert sc.sim_config.fault_type == name


def test_simulate_and_detect_mf_dropout_and_imu_drift():
    sc = AVAILABLE_SCENARIOS["mf_dropout_and_imu_drift"]
    true_df, imu_df, gnss_df = run_simulation(sc.sim_config)
    est_df = run_estimator(imu_df, gnss_df, dt=sc.sim_config.dt)
    mon_df = apply_monitor_state(est_df, gnss_df)

    states = mon_df["state"].unique()
    assert "LOST" in states or "UNTRUSTED" in states or "DEGRADED" in states
    # After fault recovery (t > 25s), state recovers toward TRUSTED
    post_fault = mon_df[mon_df["t"] > 30.0]
    assert (post_fault["state"] == "TRUSTED").any()


def test_simulate_and_detect_mf_jump_and_delay():
    sc = AVAILABLE_SCENARIOS["mf_jump_and_delay"]
    true_df, imu_df, gnss_df = run_simulation(sc.sim_config)
    est_df = run_estimator(imu_df, gnss_df, dt=sc.sim_config.dt)
    mon_df = apply_monitor_state(est_df, gnss_df)

    # During jump + delay window (15-20s), monitor should detect non-trusted state
    in_fault = mon_df[(mon_df["t"] >= 15.0) & (mon_df["t"] <= 20.0)]
    assert (in_fault["state"] != "TRUSTED").any()


def test_simulate_and_detect_mf_stale_and_gap():
    sc = AVAILABLE_SCENARIOS["mf_stale_and_gap"]
    true_df, imu_df, gnss_df = run_simulation(sc.sim_config)
    est_df = run_estimator(imu_df, gnss_df, dt=sc.sim_config.dt)
    mon_df = apply_monitor_state(est_df, gnss_df)

    in_fault = mon_df[(mon_df["t"] >= 20.0) & (mon_df["t"] <= 30.0)]
    assert (in_fault["state"] != "TRUSTED").any()


def test_simulate_and_detect_mf_noise_and_maneuver():
    sc = AVAILABLE_SCENARIOS["mf_noise_and_maneuver"]
    true_df, imu_df, gnss_df = run_simulation(sc.sim_config)
    est_df = run_estimator(imu_df, gnss_df, dt=sc.sim_config.dt)
    mon_df = apply_monitor_state(est_df, gnss_df)

    assert not mon_df.empty
    assert "state" in mon_df.columns
