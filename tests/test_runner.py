import json
import os

from src.data_io import load_experiment
from src.runner import (
    build_experiment_config,
    get_scenario,
    list_scenarios,
    run_all_scenarios,
    run_experiment,
)


def test_scenario_registry_starts_with_week2_fault_cases():
    scenarios = list_scenarios()
    # Check that baseline Week 2 scenarios are registered
    baseline = {"gnss_dropout_5s", "gnss_jump_5m", "healthy", "imu_bias_drift_10s"}
    assert baseline.issubset(set(scenarios))
    # Additional timing fault scenarios may be present (Person H work)


def test_experiment_config_preserves_scenario_metadata():
    scenario = get_scenario("healthy")
    config = build_experiment_config(scenario)

    assert config["scenario_name"] == "healthy"
    assert config["scenario_metadata"]["fault"]["type"] == "none"
    assert "fault_onset_time" in config
    assert "fault_duration" in config


def test_run_experiment_writes_standard_contract(tmp_path):
    exp_dir, _, _, _, metrics = run_experiment(
        scenario_name="healthy",
        output_root=str(tmp_path),
        experiment_id="test_healthy",
    )

    expected_files = {
        "config.json",
        "raw_data.csv",
        "estimate.csv",
        "metrics.json",
        "gnss_data.csv",
        "trajectory_plot.png",
    }
    assert expected_files.issubset(set(os.listdir(exp_dir)))

    config, raw_df, estimate_df, loaded_metrics = load_experiment(exp_dir)
    assert config["scenario_name"] == "healthy"
    assert len(raw_df) == len(estimate_df)
    assert {"ax", "ay"}.issubset(raw_df.columns)
    assert loaded_metrics == metrics

    with open(os.path.join(exp_dir, "config.json")) as f:
        raw_config = json.load(f)
    assert raw_config["scenario_metadata"]["fault"]["duration_s"] is None


def test_run_all_scenarios_runs_every_registered_scenario(tmp_path):
    results = run_all_scenarios(output_root=str(tmp_path))

    assert set(results.keys()) == set(list_scenarios())

    for name, (exp_dir, _, _, _, metrics) in results.items():
        assert os.path.isdir(exp_dir)
        assert "rmse_pos_m" in metrics


def test_gnss_dropout_scenario_is_registered_and_runs():
    assert "gnss_dropout_5s" in list_scenarios()
    assert "gnss_jump_5m" in list_scenarios()
    assert "imu_bias_drift_10s" in list_scenarios()

    exp_dir, _, _, _, metrics = run_experiment(
        scenario_name="gnss_dropout_5s",
        output_root="experiments",
        experiment_id="test_gnss_dropout_5s",
    )

    assert os.path.isdir(exp_dir)
    assert "rmse_pos_m" in metrics


def test_run_all_scenarios_writes_standard_contract_for_each(tmp_path):
    results = run_all_scenarios(output_root=str(tmp_path))

    expected_files = {"config.json", "raw_data.csv", "estimate.csv", "metrics.json"}
    for _name, (exp_dir, *_rest) in results.items():
        assert expected_files.issubset(set(os.listdir(exp_dir)))
