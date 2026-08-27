"""Confidence calibration and uncertainty vs. error evaluation suite.

Evaluates whether the estimator's predicted uncertainty bounds (1-sigma, 2-sigma, 3-sigma)
consistently contain actual tracking errors, and whether integrity trust states
(TRUSTED, DEGRADED, UNTRUSTED, LOST) correlate with true error severity.

Generates reports/confidence_calibration.png and reports/confidence_calibration_summary.csv.
"""

from __future__ import annotations

import argparse
import os
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.ekf import run_estimator
from src.integrity_monitor import apply_monitor_state
from src.runner import AVAILABLE_SCENARIOS
from src.simulator import run_simulation


def compute_calibration_dataframe(scenario_name: str = "gnss_jump_5m", seed: int = 42) -> pd.DataFrame:
    """Run a scenario and compute rich uncertainty, error, and reason code metrics."""
    scenario = AVAILABLE_SCENARIOS[scenario_name]
    cfg = scenario.sim_config
    cfg = cfg.__class__(**{**cfg.__dict__, "seed": seed})

    true_df, imu_df, gnss_df = run_simulation(cfg)
    raw_df = pd.merge(true_df, imu_df, on="t", how="inner")
    est_df = run_estimator(imu_df, gnss_df, dt=cfg.dt)
    mon_df = apply_monitor_state(est_df, gnss_df)

    merged = pd.merge(raw_df, mon_df, on="t", how="inner")

    # True error against simulated ground truth
    err_x = merged["true_x"] - merged["est_x"]
    err_y = merged["true_y"] - merged["est_y"]
    pos_err = np.sqrt(err_x**2 + err_y**2)

    err_vx = merged["true_vx"] - merged["est_vx"]
    err_vy = merged["true_vy"] - merged["est_vy"]
    vel_err = np.sqrt(err_vx**2 + err_vy**2)

    merged["pos_error_m"] = pos_err
    merged["vel_error_mps"] = vel_err

    # Predicted position uncertainty derived from filter covariance trace
    # (Horizontal position variance accounts for ~2/6 of full 6-state covariance trace)
    if "cov_trace" in merged.columns:
        sigma_pos = np.sqrt(np.maximum(0.01, merged["cov_trace"] / 3.0))
    else:
        sigma_pos = pd.Series(cfg.gnss_pos_noise_std, index=merged.index)

    merged["sigma_pos_1"] = sigma_pos
    merged["sigma_pos_2"] = 2.0 * sigma_pos
    merged["sigma_pos_3"] = 3.0 * sigma_pos

    # Containment indicators
    merged["inside_1sigma"] = pos_err <= merged["sigma_pos_1"]
    merged["inside_2sigma"] = pos_err <= merged["sigma_pos_2"]
    merged["inside_3sigma"] = pos_err <= merged["sigma_pos_3"]

    return merged


def generate_calibration_plots(df: pd.DataFrame, out_path: str = "reports/confidence_calibration.png") -> dict[str, float]:
    """Generate multi-panel confidence calibration and reliability plots."""
    fig, axs = plt.subplots(2, 2, figsize=(14, 10))

    # --- Panel 1: Error vs 2-sigma envelope over time ---
    ax1 = axs[0, 0]
    ax1.plot(df["t"], df["pos_error_m"], label="Actual Position Error (m)", color="#1f77b4", lw=1.8)
    ax1.plot(df["t"], df["sigma_pos_2"], label=r"Estimated $2\sigma$ Uncertainty", color="#ff7f0e", linestyle="--", lw=1.5)
    ax1.plot(df["t"], df["sigma_pos_3"], label=r"Estimated $3\sigma$ Bound", color="#d62728", linestyle=":", lw=1.2)

    # Shade non-trusted regions
    degraded_mask = df["state"] == "DEGRADED"
    untrusted_mask = df["state"].isin(["UNTRUSTED", "LOST"])

    if degraded_mask.any():
        ax1.fill_between(df["t"], 0, df["pos_error_m"].max() * 1.1, where=degraded_mask, color="orange", alpha=0.2, label="DEGRADED State")
    if untrusted_mask.any():
        ax1.fill_between(df["t"], 0, df["pos_error_m"].max() * 1.1, where=untrusted_mask, color="red", alpha=0.2, label="UNTRUSTED State")

    ax1.set_xlabel("Time (s)")
    ax1.set_ylabel("Error / Uncertainty (m)")
    ax1.set_title("Position Error vs. Estimated Uncertainty Envelope")
    ax1.grid(True, linestyle="--", alpha=0.6)
    ax1.legend(loc="upper right", fontsize=8)

    # --- Panel 2: Reliability / Calibration Diagram ---
    ax2 = axs[0, 1]
    nominal_levels = [68.27, 95.45, 99.73]
    empirical_levels = [
        float(df["inside_1sigma"].mean() * 100),
        float(df["inside_2sigma"].mean() * 100),
        float(df["inside_3sigma"].mean() * 100),
    ]

    x_bars = np.arange(len(nominal_levels))
    width = 0.35
    ax2.bar(x_bars - width/2, nominal_levels, width, label="Theoretical Gaussian Coverage (%)", color="#2ca02c", alpha=0.7)
    ax2.bar(x_bars + width/2, empirical_levels, width, label="Empirical Coverage (%)", color="#1f77b4", alpha=0.85)

    ax2.set_xticks(x_bars)
    ax2.set_xticklabels([r"$1\sigma$ (68.3%)", r"$2\sigma$ (95.5%)", r"$3\sigma$ (99.7%)"])
    ax2.set_ylabel("Coverage Percentage (%)")
    ax2.set_title("Uncertainty Containment Calibration (Reliability)")
    ax2.set_ylim(0, 115)
    ax2.grid(True, linestyle="--", alpha=0.6)
    ax2.legend(loc="lower right")

    for i in range(len(nominal_levels)):
        ax2.text(x_bars[i] - width/2, nominal_levels[i] + 1.5, f"{nominal_levels[i]:.1f}%", ha="center", fontsize=9)
        ax2.text(x_bars[i] + width/2, empirical_levels[i] + 1.5, f"{empirical_levels[i]:.1f}%", ha="center", fontsize=9, fontweight="bold")

    # --- Panel 3: Error distribution by Trust State ---
    ax3 = axs[1, 0]
    states = ["TRUSTED", "DEGRADED", "UNTRUSTED"]
    box_data = [df[df["state"] == st]["pos_error_m"].dropna().values for st in states]
    plot_states = [st for st, data in zip(states, box_data) if len(data) > 0]
    plot_data = [data for data in box_data if len(data) > 0]

    if plot_data:
        bp = ax3.boxplot(plot_data, tick_labels=plot_states, patch_artist=True)
        colors = ["#2ca02c", "#ff7f0e", "#d62728"]
        for patch, color in zip(bp["boxes"], colors[:len(plot_data)]):
            patch.set_facecolor(color)
            patch.set_alpha(0.6)

    ax3.set_ylabel("Actual Position Error (m)")
    ax3.set_title("Position Error Severity Across Trust States")
    ax3.grid(True, linestyle="--", alpha=0.6)

    # --- Panel 4: Innovation Norm & State Transitions ---
    ax4 = axs[1, 1]
    if "innovation_norm" in df.columns:
        ax4.plot(df["t"], df["innovation_norm"].fillna(0.0), label="Instantaneous NIS", color="#9467bd", lw=1.2, alpha=0.7)
    ax4.axhline(15.0, color="orange", linestyle="--", label="DEGRADED NIS Gate (15.0)")
    ax4.axhline(30.0, color="red", linestyle="--", label="UNTRUSTED NIS Gate (30.0)")

    ax4.set_xlabel("Time (s)")
    ax4.set_ylabel("NIS Statistic")
    ax4.set_title("Innovation Residual & State Boundary Crossings")
    ax4.grid(True, linestyle="--", alpha=0.6)
    ax4.legend(loc="upper right", fontsize=8)

    plt.tight_layout()
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    plt.savefig(out_path, dpi=200)
    plt.close()

    return {
        "coverage_1sigma": empirical_levels[0],
        "coverage_2sigma": empirical_levels[1],
        "coverage_3sigma": empirical_levels[2],
        "mean_error_trusted": float(df[df["state"] == "TRUSTED"]["pos_error_m"].mean()) if (df["state"] == "TRUSTED").any() else 0.0,
        "mean_error_degraded": float(df[df["state"] == "DEGRADED"]["pos_error_m"].mean()) if (df["state"] == "DEGRADED").any() else 0.0,
        "mean_error_untrusted": float(df[df["state"] == "UNTRUSTED"]["pos_error_m"].mean()) if (df["state"] == "UNTRUSTED").any() else 0.0,
    }


def main():
    parser = argparse.ArgumentParser(description="Evaluate confidence calibration and uncertainty containment.")
    parser.add_argument("--scenario", default="gnss_jump_5m", help="Scenario to evaluate (default: gnss_jump_5m).")
    parser.add_argument("--seed", type=int, default=42, help="Random seed (default: 42).")
    parser.add_argument("--plot-out", default="reports/confidence_calibration.png", help="Path to output plot.")
    parser.add_argument("--csv-out", default="reports/confidence_calibration_summary.csv", help="Path to output CSV.")
    args = parser.parse_args()

    print(f"Evaluating confidence calibration on scenario '{args.scenario}' (seed={args.seed})...")
    df = compute_calibration_dataframe(scenario_name=args.scenario, seed=args.seed)
    summary = generate_calibration_plots(df, out_path=args.plot_out)

    summary_df = pd.DataFrame([summary])
    os.makedirs(os.path.dirname(args.csv_out), exist_ok=True)
    summary_df.to_csv(args.csv_out, index=False)

    print("\n=== Confidence Calibration Summary ===")
    print(summary_df.to_string(index=False))
    print(f"\nSaved plot to {args.plot_out}")
    print(f"Saved summary to {args.csv_out}")


if __name__ == "__main__":
    main()
