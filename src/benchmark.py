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

Detection/false-alarm columns (detected, detection_time_s, false_alarm,
recovery_time_s) are computed from the estimate_df's "state" column against
the scenario's fault_onset_s/fault_duration_s metadata. Right now every
scenario's state column is always "TRUSTED" (Person A/N's integrity-monitor
state machine isn't built yet), so these columns will show
detected=False/None across the board - that's expected, not a bug. Once the
TRUSTED/DEGRADED/UNTRUSTED/LOST state machine lands, this file needs no
changes; the numbers will just start being real.

Usage:
    python -m src.benchmark                  # scan experiments/, print + save table
    python -m src.benchmark --out reports/benchmark_v0.csv
"""

from __future__ import annotations

import argparse
import os

import pandas as pd

from src.data_io import load_experiment

_NON_TRUSTED_STATES = {"DEGRADED", "UNTRUSTED", "LOST"}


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


def compute_detection_metrics(
    estimate_df: pd.DataFrame,
    fault_onset_s: float | None,
    fault_duration_s: float | None,
) -> dict:
    """Derive detected / detection_time_s / false_alarm / recovery_time_s
    from the estimate_df's "state" column against the known fault window.

    Requires an EstimateResult-shaped DataFrame with "t" and "state"
    columns. Works for the no-fault case too (fault_onset_s=None): any
    non-TRUSTED state anywhere is then treated as a false alarm.
    """
    if "state" not in estimate_df.columns or "t" not in estimate_df.columns or len(estimate_df) == 0:
        return {
            "detected": None,
            "detection_time_s": None,
            "false_alarm": None,
            "recovery_time_s": None,
        }

    non_trusted = estimate_df[estimate_df["state"].isin(_NON_TRUSTED_STATES)]

    if fault_onset_s is None:
        # No injected fault: any non-TRUSTED state at all is a false alarm.
        false_alarm = len(non_trusted) > 0
        return {
            "detected": None,
            "detection_time_s": None,
            "false_alarm": false_alarm,
            "recovery_time_s": None,
        }

    fault_end_s = fault_onset_s + fault_duration_s if fault_duration_s is not None else None

    before_onset = non_trusted[non_trusted["t"] < fault_onset_s]
    false_alarm = len(before_onset) > 0

    after_onset = non_trusted[non_trusted["t"] >= fault_onset_s]
    detected = len(after_onset) > 0
    detection_time_s = float(after_onset["t"].iloc[0] - fault_onset_s) if detected else None

    recovery_time_s = None
    if detected and fault_end_s is not None:
        after_fault_end = estimate_df[estimate_df["t"] >= fault_end_s]
        recovered = after_fault_end[after_fault_end["state"] == "TRUSTED"]
        if len(recovered) > 0:
            recovery_time_s = float(recovered["t"].iloc[0] - fault_end_s)

    return {
        "detected": detected,
        "detection_time_s": detection_time_s,
        "false_alarm": false_alarm,
        "recovery_time_s": recovery_time_s,
    }


def build_benchmark_table(base_dir: str = "experiments") -> pd.DataFrame:
    """
    One row per scenario (most recent run of each), with config metadata,
    detection/false-alarm metrics, and error metrics flattened into columns.
    Matches the Week 2 gate table shape:
    scenario | detected | detection_time | state_reached | recovery_behaviour
    plus whatever error metrics compute_error_metrics produced.
    """
    runs = _latest_run_per_scenario(base_dir)
    rows = []

    for scenario_name, exp_dir in sorted(runs.items()):
        config, _, estimate_df, metrics = load_experiment(exp_dir)
        fault_meta = config.get("scenario_metadata", {}).get("fault", {})
        fault_onset_s = fault_meta.get("onset_time_s")
        fault_duration_s = fault_meta.get("duration_s")

        final_state = None
        if "state" in estimate_df.columns and len(estimate_df) > 0:
            final_state = estimate_df["state"].iloc[-1]

        detection = compute_detection_metrics(estimate_df, fault_onset_s, fault_duration_s)

        row = {
            "scenario": scenario_name,
            "experiment_dir": exp_dir.replace(os.sep, "/"),
            "fault_type": fault_meta.get("type", "none"),
            "fault_onset_s": fault_onset_s,
            "fault_duration_s": fault_duration_s,
            "final_state": final_state,
            **detection,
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
