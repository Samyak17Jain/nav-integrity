"""
Diagnose what's still driving the EKF-vs-PX4 disagreement on a real PX4
log, after the quaternion body->NED rotation fix.

History (see docs/px4_comparison.md for full detail):
  - Yaw-only rotation (first fix) did NOT help on run_01.ulg: RMSE
    866.84cm -> 889.32cm (worse). This script's roll/pitch/yaw
    correlation found disagreement correlates far more with roll
    (0.570) and pitch (0.624) than yaw (0.121), and pitch reached
    ~87deg - near Euler angles' gimbal-lock boundary.
  - Full quaternion rotation (second fix, no Euler angles, no gravity
    compensation - ruled out by construction, see px4_conversion.py's
    docstring) reduced RMSE to 627.27cm (-27.6% vs. original) - a real
    but partial improvement. Still >12x PX4's own 50.13cm error floor.
  - Current theory (2026-08-25, stage 5): attitude/IMU timestamp
    matching staleness during fast rotation. px4_conversion.py's
    _interpolate_quaternion() now SLERP-interpolates between
    bracketing attitude samples instead of snapping to the nearest
    one - this script's angular-rate correlation checks whether
    disagreement tracks rotation *speed*, which is what staleness
    would predict (more staleness error the faster the vehicle is
    turning), separately from the angle-magnitude correlations above.

This script does not implement fixes itself (except reading the
now-SLERP-based rotation's output via compute_disagreement_df, which
calls the real pipeline) - it measures things to decide where to look
next.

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

from src.px4_adapter import (
    load_attitude_quaternion_df,
    load_attitude_rpy_df,
    load_gnss_samples,
    load_imu_samples,
)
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


def compute_angular_rate_df(ulog: ULog, t0_ns: int) -> pd.DataFrame:
    """Angular rate (rad/s) between consecutive attitude samples, via
    the quaternion geodesic angle divided by dt - captures rotation
    about any axis (not just yaw), so it's a direct test of the
    "attitude staleness during fast rotation" theory: if disagreement
    correlates with how fast the vehicle is rotating (not just how far
    it's rotated), that's evidence for a timing/interpolation-related
    contributor rather than a purely geometric one.

    Each rate value describes the interval between two consecutive
    attitude samples; assigned to that interval's midpoint timestamp
    for correlation against the (differently-sampled) disagreement
    series.
    """
    attitude = load_attitude_quaternion_df(ulog)
    if len(attitude) < 2:
        return pd.DataFrame({"t": pd.Series(dtype="float64"), "angular_rate_radps": pd.Series(dtype="float64")})

    attitude = attitude.sort_values("timestamp_ns").reset_index(drop=True)
    q = attitude[["qw", "qx", "qy", "qz"]].to_numpy()
    ts_ns = attitude["timestamp_ns"].to_numpy()

    dot = np.abs(np.sum(q[:-1] * q[1:], axis=1))
    dot = np.clip(dot, -1.0, 1.0)
    angle_rad = 2.0 * np.arccos(dot)
    dt_s = (ts_ns[1:] - ts_ns[:-1]) * 1e-9
    with np.errstate(divide="ignore", invalid="ignore"):
        rate = np.where(dt_s > 0, angle_rad / dt_s, 0.0)

    mid_t_ns = (ts_ns[:-1].astype(np.int64) + ts_ns[1:].astype(np.int64)) // 2
    return pd.DataFrame({
        "t": (mid_t_ns - t0_ns) * 1e-9,
        "angular_rate_radps": rate,
    })


def attach_angular_rate(merged: pd.DataFrame, ulog: ULog, t0_ns: int) -> pd.DataFrame:
    """Nearest-match angular rate onto an already-attitude-merged
    disagreement DataFrame (see attach_attitude)."""
    rate_df = compute_angular_rate_df(ulog, t0_ns)
    if rate_df.empty:
        return merged.assign(angular_rate_radps=np.nan)

    return pd.merge_asof(
        merged.sort_values("t"),
        rate_df.sort_values("t"),
        on="t", direction="nearest", tolerance=_ATTITUDE_MATCH_TOLERANCE_S,
    )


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

    fig, axes = plt.subplots(4, 1, figsize=(12, 12), sharex=True)

    axes[0].plot(merged["t"], merged["disagreement_m"])
    axes[0].set_ylabel("disagreement (m)")
    axes[0].set_title("EKF-vs-PX4 disagreement vs attitude over time")

    axes[1].plot(merged["t"], np.degrees(merged["roll_rad"]), label="roll")
    axes[1].plot(merged["t"], np.degrees(merged["pitch_rad"]), label="pitch")
    axes[1].set_ylabel("roll/pitch (deg)")
    axes[1].legend()

    axes[2].plot(merged["t"], np.degrees(merged["yaw_rad"]))
    axes[2].set_ylabel("yaw (deg)")

    if "angular_rate_radps" in merged.columns:
        axes[3].plot(merged["t"], np.degrees(merged["angular_rate_radps"]))
    axes[3].set_ylabel("angular rate (deg/s)")
    axes[3].set_xlabel("time (s)")

    fig.tight_layout()
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    fig.savefig(out_path, dpi=120)
    plt.close(fig)


def rmse_by_angular_rate_threshold(merged: pd.DataFrame, threshold_radps: float) -> dict:
    """Split disagreement into a high-angular-rate segment (>= threshold)
    and everything else, and report RMSE/max/sample-share/
    squared-error-share for each.

    Added 2026-08-25 after finding (on run_01.ulg) that the aggregate
    RMSE is dominated almost entirely by a short high-rate segment: 30%
    of samples (t=20-50s on that flight) carried 99.6% of the total
    squared error, with RMSE ~1153cm inside that window vs ~50cm
    outside it (matching PX4's own ~50cm error floor almost exactly).
    This makes that split worth computing on any log, not just eyeballing
    the plot - a single aggregate RMSE number can hide a "normal flight
    is fine, one extreme maneuver isn't" pattern.
    """
    high = merged[merged["angular_rate_radps"] >= threshold_radps]
    low = merged[merged["angular_rate_radps"] < threshold_radps]
    total_sq = (merged["disagreement_m"] ** 2).sum()

    def _stats(rows: pd.DataFrame) -> dict:
        if rows.empty:
            return {"n": 0, "rmse_m": None, "max_m": None, "share_of_squared_error": None}
        return {
            "n": int(len(rows)),
            "rmse_m": float(np.sqrt((rows["disagreement_m"] ** 2).mean())),
            "max_m": float(rows["disagreement_m"].max()),
            "share_of_squared_error": float((rows["disagreement_m"] ** 2).sum() / total_sq) if total_sq > 0 else None,
        }

    return {"high_rate": _stats(high), "low_rate": _stats(low)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("ulog_path")
    parser.add_argument("--plot", default=None, help="Optional path to save a diagnostic plot to.")
    parser.add_argument(
        "--high-rate-threshold-degps", type=float, default=100.0,
        help="Angular-rate threshold (deg/s) splitting 'high dynamics' from the rest of the "
             "flight for the RMSE-share breakdown (default: 100 deg/s).",
    )
    args = parser.parse_args()

    ulog = ULog(args.ulog_path)
    t0_ns = common_t0_ns(load_imu_samples(ulog), load_gnss_samples(ulog))

    yaw_cross_check(ulog, t0_ns)

    disagreement_df = compute_disagreement_df(args.ulog_path)
    merged = attach_attitude(disagreement_df, ulog, t0_ns)

    if merged.empty:
        print("No rows with both disagreement and matched attitude data - can't correlate.")
        return

    merged = attach_angular_rate(merged, ulog, t0_ns)

    print(f"=== Disagreement vs attitude correlation ({len(merged)} matched samples) ===")
    for col in ("roll_rad", "pitch_rad", "yaw_rad"):
        corr = merged["disagreement_m"].corr(merged[col].abs())
        print(f"corr(disagreement, |{col}|): {corr:.3f}")

    rate_rows = merged.dropna(subset=["angular_rate_radps"])
    if not rate_rows.empty:
        corr = rate_rows["disagreement_m"].corr(rate_rows["angular_rate_radps"])
        print(f"corr(disagreement, angular_rate): {corr:.3f}  "
              f"({len(rate_rows)} matched samples, tests the timestamp-staleness theory)")
        print(f"angular rate range: 0 to {np.degrees(rate_rows['angular_rate_radps'].max()):.1f} deg/s")
        threshold_radps = np.radians(args.high_rate_threshold_degps)
        breakdown = rmse_by_angular_rate_threshold(rate_rows, threshold_radps)
        print(f"\n=== RMSE split at {args.high_rate_threshold_degps:.0f} deg/s angular rate ===")
        for label in ("high_rate", "low_rate"):
            stats = breakdown[label]
            if stats["n"] == 0:
                print(f"{label}: no samples")
                continue
            print(
                f"{label}: n={stats['n']} ({stats['n'] / len(rate_rows) * 100:.1f}% of samples), "
                f"RMSE={stats['rmse_m'] * 100:.2f}cm, max={stats['max_m'] * 100:.2f}cm, "
                f"{stats['share_of_squared_error'] * 100:.1f}% of total squared error"
            )
    else:
        print("No angular-rate samples matched - skipping that correlation.")

    print(f"\nroll range:  {np.degrees(merged['roll_rad'].min()):.1f} to "
          f"{np.degrees(merged['roll_rad'].max()):.1f} deg")
    print(f"pitch range: {np.degrees(merged['pitch_rad'].min()):.1f} to "
          f"{np.degrees(merged['pitch_rad'].max()):.1f} deg")

    if args.plot:
        _save_plot(merged, args.plot)
        print(f"\nPlot saved to {args.plot}")


if __name__ == "__main__":
    main()
