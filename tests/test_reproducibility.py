import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd

from src.data_io import load_experiment
from src.runner import run_experiment, run_experiment_from_config, sim_config_from_saved_config
from src.simulator import SimConfig


def test_sim_config_from_saved_config_round_trips(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    exp_dir, *_ = run_experiment(scenario_name="healthy", experiment_id="original_run")
    saved_config, *_ = load_experiment(exp_dir)

    reconstructed = sim_config_from_saved_config(saved_config)

    assert isinstance(reconstructed, SimConfig)
    assert reconstructed.seed == 42
    assert reconstructed.trajectory == "constant_velocity"
    assert reconstructed.duration_s == 60.0


def test_reproduced_run_is_bit_identical_to_original(tmp_path, monkeypatch):
    """The core reproducibility guarantee: given only a saved config.json,
    rerunning produces exactly the same raw data, estimate and metrics as
    the original run. This is what makes results comparable across the team
    and across weeks."""
    monkeypatch.chdir(tmp_path)

    original_dir, orig_raw, _, orig_estimate, orig_metrics = run_experiment(
        scenario_name="healthy", experiment_id="original_run"
    )
    saved_config, *_ = load_experiment(original_dir)

    reproduced_dir, repro_raw, _, repro_estimate, repro_metrics = run_experiment_from_config(
        saved_config, experiment_id="reproduced_run"
    )

    pd.testing.assert_frame_equal(orig_raw, repro_raw)
    pd.testing.assert_frame_equal(orig_estimate, repro_estimate)
    assert orig_metrics == repro_metrics


def test_reproduced_run_writes_standard_output_contract(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    original_dir, *_ = run_experiment(scenario_name="healthy", experiment_id="original_run")
    saved_config, *_ = load_experiment(original_dir)

    reproduced_dir, *_ = run_experiment_from_config(saved_config, experiment_id="reproduced_run")

    for filename in ("config.json", "raw_data.csv", "estimate.csv", "metrics.json"):
        assert os.path.isfile(os.path.join(reproduced_dir, filename)), f"missing {filename}"
