"""
Full real-data pipeline: PX4 ULog -> stage1 -> stage2 -> EKF -> compare
against SITL ground truth.

This is the end-to-end integration script for Week 3's "run estimator on
ULog-derived data" item. It does NOT modify runner.py/data_io.py's
contract - it's a standalone script proving the full chain works, ahead
of deciding whether/how "real PX4 log" becomes a first-class scenario
type in AVAILABLE_SCENARIOS (a Week 3/4 design question, not resolved
here).

Ground truth (vehicle_local_position_groundtruth) is SITL-only - it does
not exist on real hardware. x/y in that topic are already local NED
metres (no geodetic conversion needed), unlike vehicle_gps_position's
lat/lon.

Usage: python scripts/run_real_pipeline.py /path/to/log.ulg
"""
import sys

import numpy as np
import pandas as pd
from pyulog import ULog

from src.ekf import run_estimator
from src.px4_adapter import load_attitude_quaternion_df, load_gnss_samples, load_imu_samples
from src.px4_conversion import (
    common_t0_ns,
    convert_gnss_samples,
    convert_imu_samples,
    gnss_measurements_to_df,
    imu_measurements_to_df,
)

GROUNDTRUTH_TOPIC = "vehicle_local_position_groundtruth"


def load_groundtruth_df(ulog: ULog, t0_ns: int) -> pd.DataFrame:
    """Ground truth is already in local NED metres - no geodetic
    conversion, just the same relative-time treatment as the other
    streams.

    PX4 timestamps are microseconds (docs/timestamp_contract.md §3) -
    must convert to nanoseconds (x1000) before subtracting t0_ns, which
    is already in nanoseconds. Skipping this conversion was caught during
    development: subtracting a ns-scale t0 from a raw us-scale timestamp
    caused catastrophic floating-point cancellation that silently
    collapsed every timestamp delta toward zero.
    """
    for d in ulog.data_list:
        if d.name == GROUNDTRUTH_TOPIC:
            data = d.data
            timestamp_ns = np.asarray(data["timestamp"]) * 1000  # us -> ns
            t = (timestamp_ns - t0_ns) * 1e-9
            return pd.DataFrame({
                "t": t,
                "true_x": data["x"],
                "true_y": data["y"],
            })
    raise ValueError(f"Topic {GROUNDTRUTH_TOPIC!r} not found in log")


def main():
    path = sys.argv[1]
    ulog = ULog(path)

    # --- stage 1: PX4 -> source-facing samples ---
    imu_samples = load_imu_samples(ulog)
    gnss_samples = load_gnss_samples(ulog)
    print(f"Stage 1: {len(imu_samples)} IMU samples, {len(gnss_samples)} GNSS samples")

    # --- stage 2: source-facing -> pipeline-facing measurements ---
    attitude_df = load_attitude_quaternion_df(ulog)
    print(f"Stage 1: {len(attitude_df)} attitude samples (for body->NED accel rotation)")

    t0 = common_t0_ns(imu_samples, gnss_samples)
    imu_meas = convert_imu_samples(imu_samples, t0_ns=t0, attitude_df=attitude_df)
    gnss_meas = convert_gnss_samples(gnss_samples, t0_ns=t0)

    imu_df = imu_measurements_to_df(imu_meas)
    gnss_df = gnss_measurements_to_df(gnss_meas)
    print(f"Stage 2: {len(imu_df)} IMU rows, {len(gnss_df)} GNSS rows")

    # nominal dt: median IMU sample interval (measured, not assumed - real
    # PX4 IMU rate is ~244Hz per docs/px4_measured_topics.md, not the
    # synthetic 50Hz)
    dt = float(np.median(np.diff(imu_df["t"].values)))
    print(f"Measured nominal IMU dt: {dt * 1000:.3f} ms ({1 / dt:.1f} Hz)")

    # --- run the EKF on real data ---
    estimate_df = run_estimator(imu_df, gnss_df, dt=dt)
    print(f"\nEstimator ran over {len(estimate_df)} steps")
    print(f"Final position estimate: x={estimate_df['est_x'].iloc[-1]:.3f}m "
          f"y={estimate_df['est_y'].iloc[-1]:.3f}m")
    print(f"Final bias estimate: bax={estimate_df['est_bax'].iloc[-1]:.4f} "
          f"bay={estimate_df['est_bay'].iloc[-1]:.4f}")

    # --- compare against SITL ground truth ---
    truth_df = load_groundtruth_df(ulog, t0_ns=t0)
    print(f"\nGround truth: {len(truth_df)} rows")

    # align ground truth to estimate timestamps (nearest-match, same
    # reasoning as the GNSS/IMU matching in ekf.py - real streams don't
    # share a timestamp grid). Tolerance is based on ground truth's own
    # sampling period (~50Hz/20ms), not the IMU's dt - matching against
    # the wrong stream's rate silently drops every row (caught during
    # development: IMU dt=4ms as tolerance against 20ms-spaced ground
    # truth matched 0 of 79,822 rows).
    truth_dt = float(np.median(np.diff(truth_df["t"].values)))
    match_tolerance = truth_dt / 2
    print(f"Ground truth sample period: {truth_dt * 1000:.1f} ms, "
          f"using match tolerance {match_tolerance * 1000:.1f} ms")

    merged = pd.merge_asof(
        estimate_df.sort_values("t"),
        truth_df.sort_values("t"),
        on="t",
        direction="nearest",
        tolerance=match_tolerance,
    ).dropna(subset=["true_x", "true_y"])

    if merged.empty:
        print("\nWARNING: no estimate rows matched to ground truth within tolerance.")
        return

    err_x = merged["true_x"] - merged["est_x"]
    err_y = merged["true_y"] - merged["est_y"]
    pos_err = np.sqrt(err_x**2 + err_y**2)

    print(f"\nCompared {len(merged)} of {len(estimate_df)} estimate rows against ground truth")
    print(f"RMSE position error: {np.sqrt(np.mean(pos_err**2)):.4f} m")
    print(f"Max position error:  {np.max(pos_err):.4f} m")
    print(f"Mean position error: {np.mean(pos_err):.4f} m")
    print(f"Final position error: {pos_err.iloc[-1]:.4f} m")


if __name__ == "__main__":
    main()
