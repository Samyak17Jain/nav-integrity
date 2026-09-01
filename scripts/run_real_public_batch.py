"""Batch evaluation script for real public PX4 flight logs.

Replays all .ulg files in datasets/real/px4_public/, runs the integrity monitor
with warmup and M-of-N gating, and compares monitor alerts against PX4
estimator_status_flags.
"""

from __future__ import annotations

import glob
import os
import sys
from typing import Any

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.runner import run_experiment_from_ulog


def run_all_public_logs(
    dataset_dir: str = "datasets/real/px4_public",
    output_root: str = "experiments/real_public_batch",
) -> pd.DataFrame:
    ulog_files = sorted(glob.glob(os.path.join(dataset_dir, "*.ulg")))
    if not ulog_files:
        raise FileNotFoundError(f"No .ulg files found in {dataset_dir}")

    results: list[dict[str, Any]] = []

    print(f"Found {len(ulog_files)} real public PX4 logs in {dataset_dir}.\n")

    for ulog_path in ulog_files:
        filename = os.path.basename(ulog_path)
        log_id = os.path.splitext(filename)[0]
        print(f"--> Processing: {filename}...")

        try:
            exp_dir, raw_df, gnss_df, estimate_df, metrics = run_experiment_from_ulog(
                ulog_path=ulog_path,
                output_root=output_root,
                experiment_id=log_id,
                groundtruth_topic="vehicle_local_position",
            )

            n_rows = len(estimate_df)
            trusted_pct = float((estimate_df["state"] == "TRUSTED").mean() * 100)
            degraded_pct = float((estimate_df["state"] == "DEGRADED").mean() * 100)
            untrusted_pct = float((estimate_df["state"] == "UNTRUSTED").mean() * 100)
            lost_pct = float((estimate_df["state"] == "LOST").mean() * 100)

            agreement = metrics.get("detector_vs_px4_agreement_rate")
            precision = metrics.get("detector_vs_px4_precision")
            recall = metrics.get("detector_vs_px4_recall")
            tp = metrics.get("detector_vs_px4_true_positive", 0)
            fp = metrics.get("detector_vs_px4_false_positive", 0)
            fn = metrics.get("detector_vs_px4_false_negative", 0)
            tn = metrics.get("detector_vs_px4_true_negative", 0)
            ref_pos = metrics.get("detector_vs_px4_reference_positive", 0)
            pred_pos = metrics.get("detector_vs_px4_predicted_positive", 0)

            print(f"    Done: {n_rows} rows | {trusted_pct:.1f}% TRUSTED, {degraded_pct:.1f}% DEGRADED, {untrusted_pct:.1f}% UNTRUSTED")
            if agreement is not None:
                print(f"    PX4 agreement: {agreement*100:.1f}% | Precision: {precision*100 if precision else 0:.1f}% | Recall: {recall*100 if recall else 0:.1f}%")

            results.append({
                "filename": filename,
                "status": "SUCCESS",
                "n_rows": n_rows,
                "trusted_pct": trusted_pct,
                "degraded_pct": degraded_pct,
                "untrusted_pct": untrusted_pct,
                "lost_pct": lost_pct,
                "agreement_rate": agreement,
                "precision": precision,
                "recall": recall,
                "tp": tp,
                "fp": fp,
                "fn": fn,
                "tn": tn,
                "ref_pos": ref_pos,
                "pred_pos": pred_pos,
                "note": "Replayed successfully",
            })

        except ValueError as exc:
            print(f"    Safety Guard/Rejected: {exc}")
            results.append({
                "filename": filename,
                "status": "GUARD_REJECTED",
                "n_rows": 0,
                "trusted_pct": None,
                "degraded_pct": None,
                "untrusted_pct": None,
                "lost_pct": None,
                "agreement_rate": None,
                "precision": None,
                "recall": None,
                "tp": 0,
                "fp": 0,
                "fn": 0,
                "tn": 0,
                "ref_pos": 0,
                "pred_pos": 0,
                "note": str(exc),
            })
        except Exception as exc:
            print(f"    ERROR: {exc}")
            results.append({
                "filename": filename,
                "status": "ERROR",
                "n_rows": 0,
                "trusted_pct": None,
                "degraded_pct": None,
                "untrusted_pct": None,
                "lost_pct": None,
                "agreement_rate": None,
                "precision": None,
                "recall": None,
                "tp": 0,
                "fp": 0,
                "fn": 0,
                "tn": 0,
                "ref_pos": 0,
                "pred_pos": 0,
                "note": str(exc),
            })

    summary_df = pd.DataFrame(results)
    return summary_df


if __name__ == "__main__":
    os.makedirs("reports", exist_ok=True)
    summary_df = run_all_public_logs()
    out_csv = "reports/real_public_logs_summary.csv"
    summary_df.to_csv(out_csv, index=False)
    print(f"\nSaved real logs batch summary to {out_csv}")
    print("\n" + summary_df[["filename", "status", "n_rows", "trusted_pct", "degraded_pct", "agreement_rate", "precision", "recall"]].to_string(index=False))
