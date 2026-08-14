"""
Experiment scenario runner.

This module owns the shared orchestration from simulation to saved experiment
artifacts. Week 2 fault injection should extend the scenario registry and
metadata here without changing the output contract.
"""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any

import pandas as pd

from src.data_io import save_experiment
from src.ekf import run_estimator
from src.metrics import compute_error_metrics, plot_experiment
from src.simulator import SimConfig, run_simulation


@dataclass(frozen=True)
class Scenario:
    name: str
    sim_config: SimConfig
    description: str
    metadata: dict[str, Any] = field(default_factory=dict)


AVAILABLE_SCENARIOS: dict[str, Scenario] = {
    "healthy": Scenario(
        name="healthy",
        sim_config=SimConfig(
            duration_s=60.0,
            dt=0.02,
            gnss_period_s=0.2,
            trajectory="constant_velocity",
            speed_mps=5.0,
            seed=42,
        ),
        description="Baseline no-fault synthetic IMU/GNSS run.",
        metadata={
            "fault": {
                "type": "none",
                "onset_time_s": None,
                "duration_s": None,
            }
        },
    )
}


def list_scenarios() -> list[str]:
    return sorted(AVAILABLE_SCENARIOS)


def get_scenario(name: str) -> Scenario:
    try:
        return AVAILABLE_SCENARIOS[name]
    except KeyError as exc:
        choices = ", ".join(list_scenarios())
        raise ValueError(f"Unknown scenario '{name}'. Available scenarios: {choices}") from exc


def build_experiment_config(scenario: Scenario) -> dict[str, Any]:
    """Return JSON-serializable config with room for future scenario metadata."""
    return {
        **asdict(scenario.sim_config),
        "scenario_name": scenario.name,
        "scenario_description": scenario.description,
        "scenario_metadata": scenario.metadata,
    }


def run_experiment(
    scenario_name: str = "healthy",
    output_root: str = "experiments",
    experiment_id: str | None = None,
) -> tuple[str, pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Run a named scenario and write the standard experiment output contract."""
    scenario = get_scenario(scenario_name)
    cfg = scenario.sim_config

    true_df, imu_df, gnss_df = run_simulation(cfg)
    raw_df = pd.merge(true_df, imu_df, on="t", how="inner")
    estimate_df = run_estimator(imu_df, gnss_df, dt=cfg.dt)
    metrics = compute_error_metrics(raw_df, estimate_df)

    run_id = experiment_id or f"{datetime.now().strftime('%Y-%m-%d_%H%M%S')}_{scenario.name}"
    exp_dir = os.path.join(output_root, run_id)

    save_experiment(
        exp_dir,
        config=build_experiment_config(scenario),
        raw_df=raw_df,
        estimate_df=estimate_df,
        metrics=metrics,
    )
    gnss_df.to_csv(os.path.join(exp_dir, "gnss_data.csv"), index=False)
    plot_experiment(true_df, estimate_df, gnss_df, os.path.join(exp_dir, "trajectory_plot.png"))

    return exp_dir, raw_df, gnss_df, estimate_df, metrics
