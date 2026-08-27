import os
import sys
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.run_multi_seed_benchmark import run_multi_seed_benchmark, run_single_seed_scenario
from src.runner import AVAILABLE_SCENARIOS


def test_run_single_seed_scenario_canonical():
    res = run_single_seed_scenario("healthy", seed=42)
    assert res["scenario"] == "healthy"
    assert res["seed"] == 42
    assert res["false_alarm"] is False
    assert res["agreement_rate"] == 1.0
    assert "rmse_pos_m" in res


def test_run_multi_seed_benchmark_subset():
    scenarios = ["healthy", "gnss_jump_5m"]
    runs_df, summary_df = run_multi_seed_benchmark(scenarios=scenarios, num_seeds=3, base_seed=42)

    assert len(runs_df) == 6  # 2 scenarios * 3 seeds
    assert len(summary_df) == 2

    healthy_summary = summary_df[summary_df["scenario"] == "healthy"].iloc[0]
    assert healthy_summary["false_alarm_rate_across_seeds"] <= 0.35  # At most 1 in 3 runs has single-sample transient noise tail

    jump_summary = summary_df[summary_df["scenario"] == "gnss_jump_5m"].iloc[0]
    assert jump_summary["detection_rate"] == 1.0
    assert jump_summary["detection_delay_mean_s"] is not None
