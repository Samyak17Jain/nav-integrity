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
from src.integrity_monitor import apply_monitor_state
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
    ),
    "gnss_dropout_5s": Scenario(
        name="gnss_dropout_5s",
        sim_config=SimConfig(
            duration_s=60.0,
            dt=0.02,
            gnss_period_s=0.2,
            trajectory="constant_velocity",
            speed_mps=5.0,
            seed=42,
            fault_type="gnss_dropout",
            fault_onset_time=10.0,
            fault_duration=5.0,
        ),
        description="GNSS signal drops out for 5 seconds mid-run.",
        metadata={
            "fault": {
                "type": "gnss_dropout",
                "onset_time_s": 10.0,
                "duration_s": 5.0,
            }
        },
    ),
    "gnss_jump_5m": Scenario(
        name="gnss_jump_5m",
        sim_config=SimConfig(
            duration_s=60.0,
            dt=0.02,
            gnss_period_s=0.2,
            trajectory="constant_velocity",
            speed_mps=5.0,
            seed=42,
            fault_type="gnss_jump",
            fault_onset_time=15.0,
            fault_duration=1.0,
        ),
        description="GNSS position jumps by 5 metres for a short window.",
        metadata={
            "fault": {
                "type": "gnss_jump",
                "onset_time_s": 15.0,
                "duration_s": 1.0,
            }
        },
    ),
    "imu_bias_drift_10s": Scenario(
        name="imu_bias_drift_10s",
        sim_config=SimConfig(
            duration_s=60.0,
            dt=0.02,
            gnss_period_s=0.2,
            trajectory="constant_velocity",
            speed_mps=5.0,
            seed=42,
            fault_type="imu_bias_drift",
            fault_onset_time=20.0,
            fault_duration=10.0,
        ),
        description="Accelerometer bias drifts over 10 seconds.",
        metadata={
            "fault": {
                "type": "imu_bias_drift",
                "onset_time_s": 20.0,
                "duration_s": 10.0,
            }
        },
    ),
    "gnss_timing_jitter_10ms": Scenario(
        name="gnss_timing_jitter_10ms",
        sim_config=SimConfig(
            duration_s=60.0,
            dt=0.02,
            gnss_period_s=0.2,
            trajectory="constant_velocity",
            speed_mps=5.0,
            seed=42,
            fault_type="gnss_timing_jitter",
            fault_onset_time=15.0,
            fault_duration=10.0,
        ),
        description="Small GNSS timestamp jitter (±10ms) for 10 seconds.",
        metadata={
            "fault": {
                "type": "gnss_timing_jitter",
                "onset_time_s": 15.0,
                "duration_s": 10.0,
            }
        },
    ),
    "gnss_delay_200ms": Scenario(
        name="gnss_delay_200ms",
        sim_config=SimConfig(
            duration_s=60.0,
            dt=0.02,
            gnss_period_s=0.2,
            trajectory="constant_velocity",
            speed_mps=5.0,
            seed=42,
            fault_type="gnss_delay",
            fault_onset_time=20.0,
            fault_duration=10.0,
        ),
        description="GNSS measurement arrival delayed 100-300ms for 10 seconds.",
        metadata={
            "fault": {
                "type": "gnss_delay",
                "onset_time_s": 20.0,
                "duration_s": 10.0,
            }
        },
    ),
    "gnss_stale_fix_10s": Scenario(
        name="gnss_stale_fix_10s",
        sim_config=SimConfig(
            duration_s=60.0,
            dt=0.02,
            gnss_period_s=0.2,
            trajectory="constant_velocity",
            speed_mps=5.0,
            seed=42,
            fault_type="gnss_timing_error",
            fault_onset_time=25.0,
            fault_duration=10.0,
        ),
        description="GNSS fix becomes stale (timing error marks valid=False).",
        metadata={
            "fault": {
                "type": "gnss_timing_error",
                "onset_time_s": 25.0,
                "duration_s": 10.0,
            }
        },
    ),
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


# Keys added on top of SimConfig's own fields when building an experiment
# config (see build_experiment_config). Stripped back out in
# sim_config_from_saved_config so a saved config.json round-trips into a
# SimConfig cleanly.
_NON_SIMCONFIG_KEYS = {"scenario_name", "scenario_description", "scenario_metadata"}


def sim_config_from_saved_config(saved_config: dict[str, Any]) -> SimConfig:
    """Reconstruct a SimConfig from a previously saved experiment config.json.

    This is the reproducibility path: given nothing but a config.json on
    disk, rerun the exact same simulation. Only known SimConfig fields are
    passed through - unknown/extra keys (scenario_name, etc.) are dropped
    rather than erroring, so old saved configs stay loadable if SimConfig
    gains new fields later.
    """
    known_fields = {f.name for f in SimConfig.__dataclass_fields__.values()}
    filtered = {k: v for k, v in saved_config.items() if k in known_fields}
    return SimConfig(**filtered)


def _run_pipeline(
    cfg: SimConfig,
    config_to_save: dict[str, Any],
    output_root: str,
    experiment_id: str,
) -> tuple[str, pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Shared simulate -> estimate -> save pipeline. Used by both
    run_experiment (named scenario) and run_experiment_from_config
    (reproducibility path)."""
    true_df, imu_df, gnss_df = run_simulation(cfg)
    raw_df = pd.merge(true_df, imu_df, on="t", how="inner")
    estimate_df = run_estimator(imu_df, gnss_df, dt=cfg.dt)
    estimate_df = apply_monitor_state(estimate_df, gnss_df)
    metrics = compute_error_metrics(raw_df, estimate_df)

    exp_dir = os.path.join(output_root, experiment_id)

    save_experiment(
        exp_dir,
        config=config_to_save,
        raw_df=raw_df,
        estimate_df=estimate_df,
        metrics=metrics,
    )
    gnss_df.to_csv(os.path.join(exp_dir, "gnss_data.csv"), index=False)
    plot_experiment(true_df, estimate_df, gnss_df, os.path.join(exp_dir, "trajectory_plot.png"))

    return exp_dir, raw_df, gnss_df, estimate_df, metrics


def run_experiment(
    scenario_name: str = "healthy",
    output_root: str = "experiments",
    experiment_id: str | None = None,
) -> tuple[str, pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Run a named scenario and write the standard experiment output contract."""
    scenario = get_scenario(scenario_name)
    run_id = experiment_id or f"{datetime.now().strftime('%Y-%m-%d_%H%M%S')}_{scenario.name}"
    return _run_pipeline(
        cfg=scenario.sim_config,
        config_to_save=build_experiment_config(scenario),
        output_root=output_root,
        experiment_id=run_id,
    )


def run_experiment_from_config(
    saved_config: dict[str, Any],
    output_root: str = "experiments",
    experiment_id: str | None = None,
) -> tuple[str, pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Reproducibility entry point: rerun a scenario from a previously saved
    config.json rather than from AVAILABLE_SCENARIOS. Used to spot-check that
    old experiments are exactly reproducible from disk alone."""
    cfg = sim_config_from_saved_config(saved_config)
    scenario_name = saved_config.get("scenario_name", "reproduced")
    run_id = experiment_id or f"{datetime.now().strftime('%Y-%m-%d_%H%M%S')}_{scenario_name}_reproduced"
    return _run_pipeline(
        cfg=cfg,
        config_to_save=saved_config,
        output_root=output_root,
        experiment_id=run_id,
    )


def run_all_scenarios(
    output_root: str = "experiments",
) -> dict[str, tuple[str, pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]]:
    """Run every scenario currently in AVAILABLE_SCENARIOS.

    Scenario-agnostic by construction: today this runs just "healthy";
    once Person A adds real fault scenarios to AVAILABLE_SCENARIOS, this
    picks them up automatically with no changes needed here. Returns a
    dict keyed by scenario name so callers (e.g. the benchmark CLI) can
    report per-scenario results without re-reading from disk.
    """
    results = {}
    for name in list_scenarios():
        results[name] = run_experiment(scenario_name=name, output_root=output_root)
    return results
