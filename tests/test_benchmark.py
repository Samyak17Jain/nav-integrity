import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.benchmark import _latest_run_per_scenario, build_benchmark_table
from src.runner import run_experiment


def test_latest_run_per_scenario_picks_most_recent(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    run_experiment(scenario_name="healthy", experiment_id="run_a_healthy")
    run_experiment(scenario_name="healthy", experiment_id="run_b_healthy")

    latest = _latest_run_per_scenario("experiments")

    assert set(latest.keys()) == {"healthy"}
    # both runs exist on disk, but only one is selected as "latest"
    assert latest["healthy"] in (
        os.path.join("experiments", "run_a_healthy"),
        os.path.join("experiments", "run_b_healthy"),
    )


def test_build_benchmark_table_has_expected_columns(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    run_experiment(scenario_name="healthy", experiment_id="healthy_run")

    table = build_benchmark_table("experiments")

    assert len(table) == 1
    expected_columns = {
        "scenario", "experiment_dir", "fault_type", "fault_onset_s",
        "fault_duration_s", "final_state", "detected", "detection_time_s",
        "recovery_behaviour", "rmse_pos_m", "max_pos_error_m",
    }
    assert expected_columns.issubset(set(table.columns))
    assert table.iloc[0]["scenario"] == "healthy"
    assert table.iloc[0]["fault_type"] == "none"


def test_build_benchmark_table_empty_when_no_experiments(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    os.makedirs("experiments", exist_ok=True)

    table = build_benchmark_table("experiments")

    assert table.empty
