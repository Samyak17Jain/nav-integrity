"""Multi-seed benchmarking suite for navigation integrity observer.

Evaluates detector repeatability across multiple random seeds (different noise
and timing realizations) per fault scenario. Computes distribution metrics for
detection delay, precision, recall, false alarm rate, and position RMSE.
"""

from __future__ import annotations

import argparse
import os
import sys
from dataclasses import replace
from typing import Any

import pandas as pd

# Allow direct script execution from repo root
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.benchmark import compute_detection_metrics, compute_fault_classification_metrics
from src.ekf import run_estimator
from src.integrity_monitor import (
    RECOMMENDED_CONSECUTIVE_NIS_VIOLATIONS,
    RECOMMENDED_WARMUP_PERIOD_S,
    apply_monitor_state,
)
from src.metrics import compute_error_metrics
from src.runner import AVAILABLE_SCENARIOS
from src.simulator import run_simulation


def run_single_seed_scenario(
    scenario_name: str,
    seed: int,
    warmup_period_s: float = RECOMMENDED_WARMUP_PERIOD_S,
    consecutive_violations_required: int = RECOMMENDED_CONSECUTIVE_NIS_VIOLATIONS,
) -> dict[str, Any]:
    """Run one synthetic scenario simulation and integrity evaluation on a specific seed."""
    scenario = AVAILABLE_SCENARIOS[scenario_name]
    cfg = replace(scenario.sim_config, seed=seed)

    true_df, imu_df, gnss_df = run_simulation(cfg)
    raw_df = pd.merge(true_df, imu_df, on="t", how="inner")
    estimate_df = run_estimator(imu_df, gnss_df, dt=cfg.dt)
    estimate_df = apply_monitor_state(
        estimate_df,
        gnss_df,
        warmup_period_s=warmup_period_s,
        consecutive_violations_required=consecutive_violations_required,
    )

    error_metrics = compute_error_metrics(raw_df, estimate_df)

    fault_meta = scenario.metadata.get("fault", {})
    fault_onset_s = fault_meta.get("onset_time_s")
    fault_duration_s = fault_meta.get("duration_s")

    detection_metrics = compute_detection_metrics(estimate_df, fault_onset_s, fault_duration_s)
    classification_metrics = compute_fault_classification_metrics(
        estimate_df, fault_onset_s, fault_duration_s
    )

    final_state = estimate_df["state"].iloc[-1] if "state" in estimate_df.columns else "UNKNOWN"

    return {
        "scenario": scenario_name,
        "seed": seed,
        "fault_type": fault_meta.get("type", "none"),
        "fault_onset_s": fault_onset_s,
        "fault_duration_s": fault_duration_s,
        "final_state": final_state,
        **detection_metrics,
        **classification_metrics,
        **error_metrics,
    }


def run_multi_seed_benchmark(
    scenarios: list[str] | None = None,
    num_seeds: int = 10,
    base_seed: int = 42,
    warmup_period_s: float = RECOMMENDED_WARMUP_PERIOD_S,
    consecutive_violations_required: int = RECOMMENDED_CONSECUTIVE_NIS_VIOLATIONS,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Execute the multi-seed benchmark across registered scenarios.

    Returns:
        (runs_df, summary_df): Individual run results and aggregated statistical summary.
    """
    target_scenarios = scenarios or list(AVAILABLE_SCENARIOS.keys())
    all_runs: list[dict[str, Any]] = []

    for sc_name in target_scenarios:
        for seed_idx in range(num_seeds):
            seed = base_seed + seed_idx
            res = run_single_seed_scenario(
                sc_name,
                seed,
                warmup_period_s=warmup_period_s,
                consecutive_violations_required=consecutive_violations_required,
            )
            all_runs.append(res)

    runs_df = pd.DataFrame(all_runs)

    # Aggregate summary statistics per scenario
    summary_rows: list[dict[str, Any]] = []
    for sc_name, group in runs_df.groupby("scenario"):
        fault_type = group["fault_type"].iloc[0]
        n_runs = len(group)

        is_fault = fault_type != "none"
        if is_fault:
            detection_rate = float(group["detected"].infer_objects(copy=False).fillna(False).astype(bool).mean())
            delay_series = group["detection_time_s"].dropna()
            delay_mean = float(delay_series.mean()) if len(delay_series) > 0 else None
            delay_std = float(delay_series.std()) if len(delay_series) > 1 else 0.0
            delay_min = float(delay_series.min()) if len(delay_series) > 0 else None
            delay_max = float(delay_series.max()) if len(delay_series) > 0 else None
        else:
            detection_rate = None
            delay_mean = delay_std = delay_min = delay_max = None

        fa_rate_runs = float(group["false_alarm"].fillna(False).astype(bool).mean())
        prec_mean = float(group["precision"].dropna().mean()) if len(group["precision"].dropna()) > 0 else None
        rec_mean = float(group["recall"].dropna().mean()) if len(group["recall"].dropna()) > 0 else None
        miss_mean = float(group["miss_rate"].dropna().mean()) if len(group["miss_rate"].dropna()) > 0 else None

        recovery_series = group["recovery_time_s"].dropna()
        recovery_mean = float(recovery_series.mean()) if len(recovery_series) > 0 else None
        recovery_std = float(recovery_series.std()) if len(recovery_series) > 1 else 0.0

        pos_rmse_mean = float(group["rmse_pos_m"].mean())
        pos_rmse_std = float(group["rmse_pos_m"].std()) if len(group) > 1 else 0.0

        summary_rows.append({
            "scenario": sc_name,
            "fault_type": fault_type,
            "n_seeds": n_runs,
            "detection_rate": detection_rate,
            "false_alarm_rate_across_seeds": fa_rate_runs,
            "detection_delay_mean_s": delay_mean,
            "detection_delay_std_s": delay_std,
            "detection_delay_min_s": delay_min,
            "detection_delay_max_s": delay_max,
            "recovery_delay_mean_s": recovery_mean,
            "recovery_delay_std_s": recovery_std,
            "precision_mean": prec_mean,
            "recall_mean": rec_mean,
            "miss_rate_mean": miss_mean,
            "rmse_pos_m_mean": pos_rmse_mean,
            "rmse_pos_m_std": pos_rmse_std,
        })

    summary_df = pd.DataFrame(summary_rows)
    return runs_df, summary_df


def main():
    parser = argparse.ArgumentParser(description="Run multi-seed benchmark across scenarios.")
    parser.add_argument("--num-seeds", type=int, default=10, help="Number of random seeds per scenario (default: 10).")
    parser.add_argument("--base-seed", type=int, default=42, help="Starting seed integer (default: 42).")
    parser.add_argument("--warmup-s", type=float, default=RECOMMENDED_WARMUP_PERIOD_S, help=f"Warmup duration in seconds (default: {RECOMMENDED_WARMUP_PERIOD_S}).")
    parser.add_argument("--consecutive-violations", type=int, default=RECOMMENDED_CONSECUTIVE_NIS_VIOLATIONS, help=f"M-of-N consecutive violations (default: {RECOMMENDED_CONSECUTIVE_NIS_VIOLATIONS}).")
    parser.add_argument("--runs-out", default="reports/multi_seed_runs.csv", help="Path to save raw runs CSV.")
    parser.add_argument("--summary-out", default="reports/multi_seed_benchmark_summary.csv", help="Path to save summary CSV.")
    args = parser.parse_args()

    print(f"Running multi-seed benchmark: {args.num_seeds} seeds across {len(AVAILABLE_SCENARIOS)} scenarios...")
    runs_df, summary_df = run_multi_seed_benchmark(
        num_seeds=args.num_seeds,
        base_seed=args.base_seed,
        warmup_period_s=args.warmup_s,
        consecutive_violations_required=args.consecutive_violations,
    )

    os.makedirs(os.path.dirname(args.runs_out), exist_ok=True)
    os.makedirs(os.path.dirname(args.summary_out), exist_ok=True)

    runs_df.to_csv(args.runs_out, index=False)
    summary_df.to_csv(args.summary_out, index=False)

    print("\n=== Multi-Seed Benchmark Summary ===")
    print(summary_df.to_string(index=False))
    print(f"\nRaw run results saved to {args.runs_out}")
    print(f"Summary table saved to {args.summary_out}")


if __name__ == "__main__":
    main()
