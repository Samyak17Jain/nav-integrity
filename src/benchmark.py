"""
Cross-scenario benchmark aggregation.

Reads every experiment directory under experiments/, pulls each run's
config.json + metrics.json, and produces one comparison table across all
scenarios that have been run.

This is intentionally scenario-agnostic: it does not know what "gnss_dropout"
or any other fault means. It just reads whatever metadata/metrics each run
saved. Week 2 fault scenarios (owned by Person A, added to
src/runner.py's AVAILABLE_SCENARIOS) plug in automatically - nothing here
needs to change when new scenarios are added.

Usage:
    python -m src.benchmark                  # scan experiments/, print + save table
    python -m src.benchmark --out reports/benchmark_v0.csv
"""

from __future__ import annotations

import argparse
import os

import pandas as pd

from src.data_io import load_experiment


def _latest_run_per_scenario(base_dir: str = "experiments") -> dict[str, str]:
    """Map scenario_name -> most recent experiment dir for that scenario."""
    if not os.path.isdir(base_dir):
        return {}

    latest: dict[str, tuple[float, str]] = {}
    for entry in os.listdir(base_dir):
        exp_dir = os.path.join(base_dir, entry)
        config_path = os.path.join(exp_dir, "config.json")
        if not os.path.isfile(config_path):
            continue

        try:
            config, _, _, _ = load_experiment(exp_dir)
        except Exception:
            # Skip malformed/partial experiment dirs rather than crash the whole table.
            continue

        scenario_name = config.get("scenario_name", entry)
        mtime = os.path.getmtime(config_path)

        if scenario_name not in latest or mtime > latest[scenario_name][0]:
            latest[scenario_name] = (mtime, exp_dir)

    return {name: path for name, (_, path) in latest.items()}


def build_benchmark_table(base_dir: str = "experiments") -> pd.DataFrame:
    """
    One row per scenario (most recent run of each), with config metadata and
    metrics flattened into columns. Matches the Week 2 gate table shape:
    scenario | detected | detection_time | state_reached | recovery_behaviour
    plus whatever error metrics compute_error_metrics produced.
    """
    runs = _latest_run_per_scenario(base_dir)
    rows = []

    for scenario_name, exp_dir in sorted(runs.items()):
        config, _, estimate_df, metrics = load_experiment(exp_dir)
        fault_meta = config.get("scenario_metadata", {}).get("fault", {})

        final_state = None
        if "state" in estimate_df.columns and len(estimate_df) > 0:
            final_state = estimate_df["state"].iloc[-1]

        row = {
            "scenario": scenario_name,
            "experiment_dir": exp_dir.replace(os.sep, "/"),
            "fault_type": fault_meta.get("type", "none"),
            "fault_onset_s": fault_meta.get("onset_time_s"),
            "fault_duration_s": fault_meta.get("duration_s"),
            "final_state": final_state,
            # Week 2/3 will populate detected/detection_time/recovery_behaviour
            # once the integrity monitor exists. Placeholder columns kept here
            # so downstream tooling doesn't need to change when they arrive.
            "detected": None,
            "detection_time_s": None,
            "recovery_behaviour": None,
        }
        row.update(metrics)
        rows.append(row)

    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--experiments-dir", default="experiments")
    parser.add_argument("--out", default="reports/benchmark_latest.csv")
    args = parser.parse_args()

    table = build_benchmark_table(args.experiments_dir)

    if table.empty:
        print(f"No experiments found under {args.experiments_dir}/. Run `make simulate` first.")
        return

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    table.to_csv(args.out, index=False)

    print(table.to_string(index=False))
    print(f"\nSaved to {args.out}")


if __name__ == "__main__":
    main()
