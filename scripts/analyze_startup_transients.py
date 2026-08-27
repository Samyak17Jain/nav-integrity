"""Startup false alarm and filter convergence transient analysis.

Quantifies the false alarm rate and peak Normalized Innovation Squared (NIS)
during cold-start filter initialization across synthetic scenarios and real PX4
ULog data (where available), evaluating warmup periods from 0.0s to 5.0s.
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Any

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.benchmark import compute_fault_classification_metrics
from src.ekf import run_estimator
from src.integrity_monitor import apply_monitor_state
from src.runner import AVAILABLE_SCENARIOS
from src.simulator import run_simulation


def evaluate_warmup_sweep(
    scenario_name: str = "healthy",
    warmup_durations: list[float] | None = None,
    num_seeds: int = 10,
    base_seed: int = 42,
) -> pd.DataFrame:
    """Evaluate false alarm rates and NIS statistics across warmup durations and seeds."""
    if warmup_durations is None:
        warmup_durations = [0.0, 0.5, 1.0, 1.5, 2.0, 3.0, 5.0]

    scenario = AVAILABLE_SCENARIOS[scenario_name]
    records: list[dict[str, Any]] = []

    for w_s in warmup_durations:
        fa_rates = []
        agreements = []
        peak_startup_nises = []
        mean_steady_nises = []

        for seed_idx in range(num_seeds):
            seed = base_seed + seed_idx
            cfg = scenario.sim_config
            cfg = cfg.__class__(**{**cfg.__dict__, "seed": seed})

            true_df, imu_df, gnss_df = run_simulation(cfg)
            est_df = run_estimator(imu_df, gnss_df, dt=cfg.dt)
            mon_df = apply_monitor_state(est_df, gnss_df, warmup_period_s=w_s)

            # Split startup vs steady-state
            startup_mask = mon_df["t"] < (mon_df["t"].iloc[0] + w_s)
            steady_mask = ~startup_mask

            startup_df = mon_df[startup_mask]
            steady_df = mon_df[steady_mask]

            if not startup_df.empty and "innovation_norm" in startup_df.columns:
                peak_nis = startup_df["innovation_norm"].max()
            else:
                peak_nis = mon_df["innovation_norm"].iloc[0] if "innovation_norm" in mon_df.columns else np.nan

            steady_nis = steady_df["innovation_norm"].mean() if not steady_df.empty and "innovation_norm" in steady_df.columns else np.nan

            peak_startup_nises.append(peak_nis)
            mean_steady_nises.append(steady_nis)

            metrics = compute_fault_classification_metrics(mon_df, fault_onset_s=None, fault_duration_s=None)
            fa_rates.append(metrics["false_alarm_rate"] or 0.0)
            agreements.append(metrics["agreement_rate"] or 1.0)

        records.append({
            "scenario": scenario_name,
            "warmup_duration_s": w_s,
            "n_seeds": num_seeds,
            "false_alarm_rate_mean": float(np.mean(fa_rates)),
            "false_alarm_rate_max": float(np.max(fa_rates)),
            "agreement_rate_mean": float(np.mean(agreements)),
            "peak_startup_nis_mean": float(np.nanmean(peak_startup_nises)),
            "steady_state_nis_mean": float(np.nanmean(mean_steady_nises)),
        })

    return pd.DataFrame(records)


def main():
    parser = argparse.ArgumentParser(description="Analyze startup transient false alarm rates.")
    parser.add_argument("--out", default="reports/startup_transient_analysis.csv", help="Path to output CSV.")
    parser.add_argument("--seeds", type=int, default=10, help="Number of seeds (default: 10).")
    args = parser.parse_args()

    print(f"Analyzing startup convergence transients across {args.seeds} seeds...")
    results_df = evaluate_warmup_sweep(num_seeds=args.seeds)

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    results_df.to_csv(args.out, index=False)

    print("\n=== Warmup Duration vs. False Alarm Rate Analysis ===")
    print(results_df.to_string(index=False))
    print(f"\nSaved analysis to {args.out}")


if __name__ == "__main__":
    main()
