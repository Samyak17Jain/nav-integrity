"""
Week 3: compare our EKF against PX4's own fused estimate, and separately
PX4 against ground truth, using a real SITL log.

Usage:
    python scripts/compare_against_px4.py /path/to/log.ulg

"See docs/px4_comparison.md for current findings."

Known caveat: vehicle_local_position_groundtruth's xy_valid field has
been observed to be 0 for 100% of samples across every real PX4/Gazebo
log checked so far (confirmed independently on multiple logs by both
this branch and D/H's runner.py update). load_local_position_df's
require_valid=True default (which assumes groundtruth is "valid from
t=0") does not hold on this build, so groundtruth is loaded with
require_valid=False in the direct load_local_position_df call below.

Note: run_experiment_from_ulog() (used above for the EKF-vs-PX4
comparison) now auto-defaults this correctly on its own via
reference_require_valid -- this explicit require_valid=False is only
needed here because this script calls load_local_position_df directly
for the separate PX4-vs-groundtruth comparison, bypassing that
auto-default. PX4's own vehicle_local_position estimate does NOT have
this issue and is loaded with the default (True) in both places.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd
from pyulog import ULog

from src.px4_adapter import load_attitude_yaw_df, load_gnss_samples, load_imu_samples, load_local_position_df
from src.px4_conversion import common_t0_ns
from src.runner import run_experiment_from_ulog


def main():
    if len(sys.argv) != 2:
        print("Usage: python scripts/compare_against_px4.py /path/to/log.ulg")
        sys.exit(1)
    ulog_path = sys.argv[1]

    # --- 1. our EKF vs PX4's estimate ---
    exp_dir, raw_df, gnss_df, estimate_df, metrics = run_experiment_from_ulog(
        ulog_path=ulog_path,
        groundtruth_topic="vehicle_local_position",
        experiment_id="px4_estimate_comparison",
    )
    print("=== Our EKF vs PX4 estimate ===")
    print(f"saved to: {exp_dir}")
    print(
        "NOTE: metrics.json's rmse_pos_m/true_x/true_y fields are reused "
        "here to mean 'disagreement vs PX4's estimate', NOT error vs "
        "ground truth -- see docs/px4_comparison.md before quoting these."
    )
    print(f"RMSE (disagreement vs PX4): {metrics['rmse_pos_m']*100:.2f} cm")
    print(f"max disagreement: {metrics['max_pos_error_m']*100:.2f} cm")
    print(f"matched rows: {metrics['n_matched_to_reference']} / {metrics['n_estimate_rows']}\n")

    # --- 2. PX4 vs ground truth (needed to know who's actually off) ---
    ulog = ULog(ulog_path)
    t0_ns = common_t0_ns(load_imu_samples(ulog), load_gnss_samples(ulog))
    px4_df = load_local_position_df(ulog, "vehicle_local_position", t0_ns=t0_ns)
    # require_valid=False: see module docstring -- xy_valid is 0 for all
    # groundtruth samples on this PX4 build, so the default filter would
    # silently return an empty DataFrame here.
    truth_df = load_local_position_df(
        ulog, "vehicle_local_position_groundtruth", t0_ns=t0_ns, require_valid=False,
    )

    merged = pd.merge_asof(
        px4_df.sort_values("t"), truth_df.sort_values("t"),
        on="t", direction="nearest", tolerance=0.05, suffixes=("_px4", "_true"),
    ).dropna()
    err = np.hypot(merged.x_px4 - merged.x_true, merged.y_px4 - merged.y_true)
    print("=== PX4 vs ground truth ===")
    print(f"RMSE: {np.sqrt((err**2).mean())*100:.2f} cm")
    print(f"max: {err.max()*100:.2f} cm\n")

    # --- 3. yaw range -- large yaw range + large EKF-vs-PX4 disagreement
    # is the evidence for the body->world rotation gap in
    # px4_conversion.py (see docs/px4_comparison.md). Now fixed there
    # (2026-08-25) using this same load_attitude_yaw_df function - kept
    # here too since yaw range is independently useful context for
    # reading the RMSE numbers above.
    yaw = np.degrees(load_attitude_yaw_df(ulog)["yaw_rad"].to_numpy())
    print("=== Yaw range across flight ===")
    print(f"min={yaw.min():.1f}°  max={yaw.max():.1f}°  range={yaw.max()-yaw.min():.1f}°")


if __name__ == "__main__":
    main()
