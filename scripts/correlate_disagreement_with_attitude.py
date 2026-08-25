"""
Diagnose whether roll/pitch (not just yaw) correlates with where the
EKF-vs-PX4 disagreement is worst on a real PX4 log.

Background (docs/px4_comparison.md): src/px4_conversion.py's yaw-only
body->NED accel rotation (2026-08-25 fix) did not reduce the ~17x
EKF-vs-PX4 disagreement on the original run_01.ulg flight - RMSE moved
from 866.84cm to 889.32cm (slightly worse), with a much bigger jump in
max disagreement (2395.65cm -> 3428.24cm, ~43%) than in RMSE (~2.6%).
That asymmetry doesn't look like a uniform sign/formula bug in the
rotation (independently verified against docs/coordinate_frames.md's
reference formula in code review) - it looks like an intermittent,
geometry-dependent effect. Leading theory: sensor_combined's accel is
raw, gravity-included specific force (docs/px4_raw_vs_fused.md), and
the yaw-only rotation never accounts for how roll/pitch project gravity
onto the body forward/right axes whenever the vehicle isn't level -
which real translational maneuvering (banking turns) requires.

This script does NOT change the rotation - it's still yaw-only, by
team decision (2026-08-25: diagnose first, no 3D-attitude rewrite and
no EKF changes yet). It just measures whether disagreement actually
correlates with roll/pitch, and separately cross-checks our
quaternion-derived yaw against vehicle_local_position's own heading
field where the log has one (N's suggested sanity check against a
yaw-sign/convention bug).

Usage:
    python scripts/correlate_disagreement_with_attitude.py /path/to/run_01.ulg
    python scripts/correlate_disagreement_with_attitude.py /path/to/run_01.ulg --plot reports/disagreement_vs_attitude.png
"""

from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd
from pyulog import ULog

from src.px4_adapter import load_attitude_rpy_df, load_gnss_samples, load_imu_samples
from src.px4_conversion import common_t0_ns
from src.runner import run_experiment_from_ulog

_ATTITUDE_MATCH_TOLERANCE_S = 0.02


def compute_disagreement_df(ulog_path: str) -> pd.DataFrame:
    """Per-sample disagreement between our EKF and PX4's own estimate,
    on the estimator's t grid. raw_df's "true_x"/"true_y" hold PX4's own
    estimate here, not ground truth - see run_experiment_from_ulog's
    groundtruth_topic docstring and docs/px4_comparison.md's
    column-naming caveat."""
    _, raw_df, _, estimate_df, _ = run_experiment_from_ulog(
        ulog_path=ulog_path,
        groundtruth_topic="vehicle_local_position",
        experiment_id="attitude_correlation_check",
    )
    merged = pd.merge(
        raw_df[["t", "true_x", "true_y"]],
        estimate_df[["t", "est_x", "est_y"]],
        on="t", how="inner",
    )
    merged["disagreement_m"] = np.hypot(
        merged["true_x"] - merged["est_x"], merged["true_y"] - merged["est_y"],
    )
    return merged


def attach_attitude(disagreement_df: pd.DataFrame, ulog: ULog, t0_ns: int) -> pd.DataFrame:
    """Nearest-match roll/pitch/yaw onto the disagreement DataFrame's t grid."""
    attitude = load_attitude_rpy_df(ulog).copy()
    attitude["t"] = (attitude["timestamp_ns"] - t0_ns) * 1e-9

    return pd.merge_asof(
        disagreement_df.sort_values("t"),
        attitude[["t", "roll_rad", "pitch_rad", "yaw_rad"]].sort_values("t"),
        on="t", direction="nearest", tolerance=_ATTITUDE_MATCH_TOLERANCE_S,
    ).dropna(subset=["roll_rad", "pitch_rad", "yaw_rad"])


def yaw_cross_check(ulog: ULog, t0_ns: int) -> None:
    """Does our atan2-derived yaw agree with vehicle_local_position's
    own heading field, where the log has one? Cheap way to rule out a
    yaw-sign/convention bug without a manual hand-check."""
    dataset = next((d for d in ulog.data_list if d.name == "vehicle_local_position"), None)
    if dataset is None or "heading" not in dataset.data:
        print("Skipping yaw cross-check: vehicle_local_position has no 'heading' field in this log.\n")
        return

    n = len(dataset.data["timestamp"])
    px4_heading = pd.DataFrame({
        "t": (np.asarray(dataset.data["timestamp"][:n], dtype=np.int64) * 1000 - t0_ns) * 1e-9,
        "px4_heading_rad": np.asarray(dataset.data["heading"][:n], dtype=float),
    })

    ours = load_attitude_rpy_df(ulog).copy()
    ours["t"] = (ours["timestamp_ns"] - t0_ns) * 1e-9

    merged = pd.merge_asof(
        ours[["t", "yaw_rad"]].sort_values("t"),
        px4_heading.sort_values("t"),
        on="t", direction="nearest", tolerance=_ATTITUDE_MATCH_TOLERANCE_S,
    ).dropna()

    # angle difference wrapped to [-pi, pi] - plain subtraction breaks at the +-180deg seam
    raw_diff = merged["yaw_rad"] - merged["px4_heading_rad"]
    diff = np.arctan2(np.sin(raw_diff), np.cos(raw_diff))

    print("=== Yaw cross-check: our atan2(q) vs vehicle_local_position.heading ===")
    print(f"matched samples: {len(merged)}")
    print(f"mean abs diff: {np.degrees(np.abs(diff).mean()):.2f} deg")
    print(f"max abs diff:  {np.degrees(np.abs(diff).max()):.2f} deg\n")


def _save_plot(merged: pd.DataFrame, out_path: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(3, 1, figsize=(12, 9), sharex=True)

    axes[0].plot(merged["t"], merged["disagreement_m"])
    axes[0].set_ylabel("disagreement (m)")
    axes[0].set_title("EKF-vs-PX4 disagreement vs attitude over time")

    axes[1].plot(merged["t"], np.degrees(merged["roll_rad"]), label="roll")
    axes[1].plot(merged["t"], np.degrees(merged["pitch_rad"]), label="pitch")
    axes[1].set_ylabel("roll/pitch (deg)")
    axes[1].legend()

    axes[2].plot(merged["t"], np.degrees(merged["yaw_rad"]))
    axes[2].set_ylabel("yaw (deg)")
    axes[2].set_xlabel("time (s)")

    fig.tight_layout()
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    fig.savefig(out_path, dpi=120)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("ulog_path")
    parser.add_argument("--plot", default=None, help="Optional path to save a diagnostic plot to.")
    args = parser.parse_args()

    ulog = ULog(args.ulog_path)
    t0_ns = common_t0_ns(load_imu_samples(ulog), load_gnss_samples(ulog))

    yaw_cross_check(ulog, t0_ns)

    disagreement_df = compute_disagreement_df(args.ulog_path)
    merged = attach_attitude(disagreement_df, ulog, t0_ns)

    if merged.empty:
        print("No rows with both disagreement and matched attitude data - can't correlate.")
        return

    print(f"=== Disagreement vs attitude correlation ({len(merged)} matched samples) ===")
    for col in ("roll_rad", "pitch_rad", "yaw_rad"):
        corr = merged["disagreement_m"].corr(merged[col].abs())
        print(f"corr(disagreement, |{col}|): {corr:.3f}")

    print(f"\nroll range:  {np.degrees(merged['roll_rad'].min()):.1f} to "
          f"{np.degrees(merged['roll_rad'].max()):.1f} deg")
    print(f"pitch range: {np.degrees(merged['pitch_rad'].min()):.1f} to "
          f"{np.degrees(merged['pitch_rad'].max()):.1f} deg")

    if args.plot:
        _save_plot(merged, args.plot)
        print(f"\nPlot saved to {args.plot}")


if __name__ == "__main__":
    main()
