"""
Error metrics + plotting for experiment results.

Usage:
    python -m src.metrics --latest
    python -m src.metrics --experiment experiments/2026-08-14_healthy
"""
from __future__ import annotations

import argparse
import json
import os

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from src.data_io import latest_experiment_dir, load_experiment


def compute_error_metrics(raw_df: pd.DataFrame, estimate_df: pd.DataFrame) -> dict:
    """Position AND velocity error against ground truth.

    Velocity error metrics were added alongside the real EKF (Week 1 task:
    "calculate position and velocity error") -- the original version of
    this function only computed position error.
    """
    merged = pd.merge(raw_df, estimate_df, on="t", how="inner", suffixes=("", "_est"))

    err_x = merged["true_x"] - merged["est_x"]
    err_y = merged["true_y"] - merged["est_y"]
    pos_err = np.sqrt(err_x**2 + err_y**2)

    err_vx = merged["true_vx"] - merged["est_vx"]
    err_vy = merged["true_vy"] - merged["est_vy"]
    vel_err = np.sqrt(err_vx**2 + err_vy**2)

    return {
        "rmse_pos_m": float(np.sqrt(np.mean(pos_err**2))),
        "max_pos_error_m": float(np.max(pos_err)),
        "mean_pos_error_m": float(np.mean(pos_err)),
        "final_pos_error_m": float(pos_err.iloc[-1]),
        "rmse_vel_mps": float(np.sqrt(np.mean(vel_err**2))),
        "max_vel_error_mps": float(np.max(vel_err)),
        "mean_vel_error_mps": float(np.mean(vel_err)),
        "final_vel_error_mps": float(vel_err.iloc[-1]),
        "n_samples": int(len(merged)),
    }


def plot_experiment(true_df: pd.DataFrame, estimate_df: pd.DataFrame, gnss_df: pd.DataFrame | None, out_path: str):
    fig, axes = plt.subplots(1, 2, figsize=(14, 6))

    ax = axes[0]
    ax.plot(true_df["true_x"], true_df["true_y"], label="ground truth", linewidth=2)
    ax.plot(estimate_df["est_x"], estimate_df["est_y"], label="estimate", linewidth=1.5, linestyle="--")
    if gnss_df is not None:
        ax.scatter(gnss_df["x"], gnss_df["y"], s=8, alpha=0.3, color="gray", label="raw GNSS")
    ax.set_xlabel("x (m, north)")
    ax.set_ylabel("y (m, east)")
    ax.set_title("Trajectory: truth vs GNSS vs estimate")
    ax.legend()
    ax.axis("equal")

    ax = axes[1]
    merged = pd.merge(true_df, estimate_df, on="t", how="inner")
    err = np.sqrt((merged["true_x"] - merged["est_x"])**2 + (merged["true_y"] - merged["est_y"])**2)
    ax.plot(merged["t"], err)
    ax.set_xlabel("time (s)")
    ax.set_ylabel("position error (m)")
    ax.set_title("Estimate error over time")

    fig.tight_layout()
    fig.savefig(out_path, dpi=120)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--experiment", type=str, default=None)
    parser.add_argument("--latest", action="store_true")
    args = parser.parse_args()

    exp_dir = args.experiment or latest_experiment_dir()
    config, raw_df, estimate_df, _ = load_experiment(exp_dir)
    metrics = compute_error_metrics(raw_df, estimate_df)

    with open(os.path.join(exp_dir, "metrics.json"), "w") as f:
        json.dump(metrics, f, indent=2)

    gnss_path = os.path.join(exp_dir, "gnss_data.csv")
    gnss_df = pd.read_csv(gnss_path) if os.path.exists(gnss_path) else None
    plot_path = os.path.join(exp_dir, "trajectory_plot.png")
    plot_experiment(raw_df, estimate_df, gnss_df, plot_path)

    print(f"Experiment: {exp_dir}")
    print(json.dumps(metrics, indent=2))
    print(f"Plot saved to {plot_path}")


if __name__ == "__main__":
    main()
