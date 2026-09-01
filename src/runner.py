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

import numpy as np
import pandas as pd

from src.benchmark import compute_binary_alert_metrics
from src.data_io import save_experiment
from src.ekf import run_estimator
from src.integrity_monitor import (
    RECOMMENDED_CONSECUTIVE_NIS_VIOLATIONS,
    RECOMMENDED_WARMUP_PERIOD_S,
    apply_monitor_state,
)
from src.metrics import compute_error_metrics, plot_experiment
from src.simulator import SimConfig, run_simulation

GROUNDTRUTH_TOPIC = "vehicle_local_position_groundtruth"
_NON_TRUSTED_STATES = {"DEGRADED", "UNTRUSTED", "LOST"}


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
    "mf_dropout_and_imu_drift": Scenario(
        name="mf_dropout_and_imu_drift",
        sim_config=SimConfig(
            duration_s=60.0,
            dt=0.02,
            gnss_period_s=0.2,
            trajectory="constant_velocity",
            speed_mps=5.0,
            seed=42,
            fault_type="mf_dropout_and_imu_drift",
            fault_onset_time=15.0,
            fault_duration=10.0,
        ),
        description="Multi-fault (MF-01): GNSS signal dropout combined with accelerating IMU bias drift.",
        metadata={
            "fault": {
                "type": "mf_dropout_and_imu_drift",
                "onset_time_s": 15.0,
                "duration_s": 10.0,
            }
        },
    ),
    "mf_jump_and_delay": Scenario(
        name="mf_jump_and_delay",
        sim_config=SimConfig(
            duration_s=60.0,
            dt=0.02,
            gnss_period_s=0.2,
            trajectory="constant_velocity",
            speed_mps=5.0,
            seed=42,
            fault_type="mf_jump_and_delay",
            fault_onset_time=15.0,
            fault_duration=5.0,
        ),
        description="Multi-fault (MF-02): GNSS 5m step jump combined with 100-300ms arrival latency.",
        metadata={
            "fault": {
                "type": "mf_jump_and_delay",
                "onset_time_s": 15.0,
                "duration_s": 5.0,
            }
        },
    ),
    "mf_stale_and_gap": Scenario(
        name="mf_stale_and_gap",
        sim_config=SimConfig(
            duration_s=60.0,
            dt=0.02,
            gnss_period_s=0.2,
            trajectory="constant_velocity",
            speed_mps=5.0,
            seed=42,
            fault_type="mf_stale_and_gap",
            fault_onset_time=20.0,
            fault_duration=10.0,
        ),
        description="Multi-fault (MF-03): Frozen GNSS fix arriving with intermittent packet drops.",
        metadata={
            "fault": {
                "type": "mf_stale_and_gap",
                "onset_time_s": 20.0,
                "duration_s": 10.0,
            }
        },
    ),
    "mf_noise_and_maneuver": Scenario(
        name="mf_noise_and_maneuver",
        sim_config=SimConfig(
            duration_s=60.0,
            dt=0.02,
            gnss_period_s=0.2,
            trajectory="turning_motion",
            speed_mps=5.0,
            seed=42,
            fault_type="mf_noise_and_maneuver",
            fault_onset_time=15.0,
            fault_duration=10.0,
        ),
        description="Multi-fault (MF-04): 3x elevated IMU/GNSS noise floor during turning maneuver.",
        metadata={
            "fault": {
                "type": "mf_noise_and_maneuver",
                "onset_time_s": 15.0,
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
    estimate_df = apply_monitor_state(
        estimate_df,
        gnss_df,
        warmup_period_s=RECOMMENDED_WARMUP_PERIOD_S,
        consecutive_violations_required=RECOMMENDED_CONSECUTIVE_NIS_VIOLATIONS,
    )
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


def _compare_detector_to_px4_status(
    estimate_df: pd.DataFrame,
    px4_status_df: pd.DataFrame,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Align detector states to PX4 status flags on the estimate time grid."""
    if px4_status_df.empty or "px4_state" not in px4_status_df.columns:
        return pd.DataFrame(), {
            "detector_vs_px4_status_available": False,
            "px4_status_rows": 0,
        }

    comparison_df = pd.merge_asof(
        estimate_df[["t", "state"]].sort_values("t"),
        px4_status_df.sort_values("t"),
        on="t",
        direction="backward",
    ).dropna(subset=["px4_state"]).reset_index(drop=True)

    if comparison_df.empty:
        return comparison_df, {
            "detector_vs_px4_status_available": False,
            "px4_status_rows": int(len(px4_status_df)),
        }

    comparison_df["detector_alert"] = comparison_df["state"].isin(_NON_TRUSTED_STATES)
    comparison_df["px4_alert"] = comparison_df["px4_state"].isin(_NON_TRUSTED_STATES)
    comparison_df["state_match"] = comparison_df["state"] == comparison_df["px4_state"]

    metrics = compute_binary_alert_metrics(
        comparison_df["px4_alert"],
        comparison_df["detector_alert"],
        prefix="detector_vs_px4_",
    )
    metrics["detector_vs_px4_status_available"] = True
    metrics["detector_vs_px4_state_match_rate"] = float(comparison_df["state_match"].mean())
    metrics["px4_status_rows"] = int(len(px4_status_df))

    return comparison_df, metrics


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


def run_experiment_from_ulog(
    ulog_path: str,
    output_root: str = "experiments",
    experiment_id: str | None = None,
    groundtruth_topic: str = GROUNDTRUTH_TOPIC,
    reference_require_valid: bool | None = None,
) -> tuple[str, pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Replay from ULog: run the real EKF pipeline against a real PX4
    SITL log instead of a synthetic scenario, and write the exact same
    experiment output contract _run_pipeline produces (config.json,
    raw_data.csv, estimate.csv, metrics.json, gnss_data.csv,
    trajectory_plot.png) - so a real-log run drops into the same
    load_experiment()/benchmark-table tooling as any synthetic scenario.

    This promotes scripts/run_real_pipeline.py (D, Week3) from a
    standalone proof script into a first-class entry point, now that
    Person N's merge_asof timestamp matching (e7a6802) makes
    run_estimator() safe to call on real, independently-clocked streams.

    groundtruth_topic defaults to the SITL-only simulated-truth topic.
    Pass "vehicle_local_position" instead to compare against PX4's own
    fused estimate rather than ground truth (Person N's open Week3 item,
    "compare against PX4's own estimate") - same topic shape, same code
    path, just a different reference to score against.

    reference_require_valid controls whether load_local_position_df
    filters the reference stream by its own xy_valid flag before
    scoring. Default (None) auto-decides by topic: False for
    "vehicle_local_position_groundtruth" (checked across two separate
    real logs from this PX4/Gazebo build, including a genuinely flown
    93s-armed trajectory - xy_valid is 0 for every single sample on
    that topic in both; the field exists in the schema but isn't
    actually populated for simulated ground truth here, so requiring it
    silently produces zero usable rows rather than a real filter). True
    for "vehicle_local_position" (PX4's own fused estimate, where
    xy_valid reflects real EKF convergence and dropping not-yet-valid
    rows is the correct behavior, not a bug to work around). Pass an
    explicit True/False to override this if a different PX4 build
    behaves differently - don't assume this holds everywhere.

    Requires pyulog; imported lazily so importing this module doesn't
    require pyulog for callers who only run synthetic scenarios.
    """
    from pyulog import ULog

    from src.px4_adapter import (
        load_attitude_quaternion_df,
        load_estimator_status_flags_df,
        load_gnss_samples,
        load_imu_samples,
        load_local_position_df,
    )
    from src.px4_conversion import (
        common_t0_ns,
        convert_gnss_samples,
        convert_imu_samples,
        gnss_measurements_to_df,
        imu_measurements_to_df,
    )

    if reference_require_valid is None:
        reference_require_valid = groundtruth_topic != GROUNDTRUTH_TOPIC

    ulog = ULog(ulog_path)

    # --- stage 1 + stage 2: ULog -> pipeline-facing DataFrames ---
    imu_samples = load_imu_samples(ulog)
    gnss_samples = load_gnss_samples(ulog)
    attitude_df = load_attitude_quaternion_df(ulog)
    t0_ns = common_t0_ns(imu_samples, gnss_samples)

    # attitude_df rotates body-frame accel into NED using the full
    # quaternion (not just yaw - see px4_conversion.py's docstring for
    # why); the synthetic scenario path never calls convert_imu_samples.
    imu_df = imu_measurements_to_df(
        convert_imu_samples(imu_samples, t0_ns=t0_ns, attitude_df=attitude_df)
    )
    gnss_df = gnss_measurements_to_df(convert_gnss_samples(gnss_samples, t0_ns=t0_ns))

    # Measured, not assumed: real PX4 IMU rate (~244Hz) differs from the
    # synthetic scenarios' fixed 50Hz, per scripts/run_real_pipeline.py.
    dt = float(np.median(np.diff(imu_df["t"].to_numpy())))

    # --- run the real estimator + trust-state machine on real data ---
    estimate_df = run_estimator(imu_df, gnss_df, dt=dt)
    estimate_df = apply_monitor_state(
        estimate_df,
        gnss_df,
        warmup_period_s=RECOMMENDED_WARMUP_PERIOD_S,
        consecutive_violations_required=RECOMMENDED_CONSECUTIVE_NIS_VIOLATIONS,
    )
    px4_status_df = load_estimator_status_flags_df(ulog, t0_ns=t0_ns)
    detector_vs_px4_df, detector_vs_px4_metrics = _compare_detector_to_px4_status(
        estimate_df, px4_status_df,
    )

    # --- reference (ground truth or PX4's own estimate) ---
    truth_df = load_local_position_df(
        ulog, groundtruth_topic, t0_ns=t0_ns, include_velocity=True,
        require_valid=reference_require_valid,
    ).rename(columns={"x": "true_x", "y": "true_y", "vx": "true_vx", "vy": "true_vy"})

    if truth_df.empty:
        raise ValueError(
            f"{groundtruth_topic!r} has zero rows after loading (before "
            "even attempting to match against IMU timestamps) - check the "
            "log actually contains that topic, or that "
            "reference_require_valid isn't filtering out every row (see "
            "this function's docstring for a known case where xy_valid "
            "is 0 for the entire groundtruth stream)."
        )

    truth_dt = float(np.median(np.diff(truth_df["t"].to_numpy())))
    match_tolerance = truth_dt / 2

    # raw_df is anchored to the IMU's t grid (same grid estimate_df uses)
    # so compute_error_metrics' inner join on t lines up exactly, mirroring
    # the exact-match merge _run_pipeline does for synthetic data. Real
    # ground truth/estimate streams don't share a timestamp grid, so
    # nearest-match with a tolerance is required here, same reasoning as
    # ekf.py's GNSS matching (e7a6802).
    raw_df = pd.merge_asof(
        imu_df.sort_values("t"),
        truth_df.sort_values("t"),
        on="t",
        direction="nearest",
        tolerance=match_tolerance,
    ).dropna(subset=["true_x", "true_y"]).reset_index(drop=True)

    if raw_df.empty:
        raise ValueError(
            f"No IMU rows matched to {groundtruth_topic!r} within "
            f"{match_tolerance * 1000:.1f}ms tolerance - check the log "
            "actually contains that topic (SITL-only for groundtruth)."
        )

    metrics = compute_error_metrics(raw_df, estimate_df)
    metrics["n_estimate_rows"] = int(len(estimate_df))
    metrics["n_matched_to_reference"] = int(len(raw_df))
    metrics["reference_topic"] = groundtruth_topic
    metrics.update(detector_vs_px4_metrics)

    config_to_save = {
        "scenario_name": experiment_id or "px4_replay",
        "scenario_description": f"Replay of real PX4 SITL log: {os.path.basename(ulog_path)}",
        "source_ulog_path": os.path.abspath(ulog_path),
        "reference_topic": groundtruth_topic,
        "reference_require_valid": reference_require_valid,
        "measured_imu_dt_s": dt,
        "n_imu_samples": int(len(imu_df)),
        "n_gnss_samples": int(len(gnss_df)),
        "n_px4_status_samples": int(len(px4_status_df)),
    }

    run_id = experiment_id or (
        f"{datetime.now().strftime('%Y-%m-%d_%H%M%S')}_"
        f"px4_replay_{os.path.splitext(os.path.basename(ulog_path))[0]}"
    )
    exp_dir = os.path.join(output_root, run_id)

    save_experiment(
        exp_dir,
        config=config_to_save,
        raw_df=raw_df,
        estimate_df=estimate_df,
        metrics=metrics,
    )
    gnss_df.to_csv(os.path.join(exp_dir, "gnss_data.csv"), index=False)
    if not px4_status_df.empty:
        px4_status_df.to_csv(os.path.join(exp_dir, "px4_estimator_status.csv"), index=False)
    if not detector_vs_px4_df.empty:
        detector_vs_px4_df.to_csv(os.path.join(exp_dir, "detector_vs_px4_status.csv"), index=False)
    plot_experiment(raw_df, estimate_df, gnss_df, os.path.join(exp_dir, "trajectory_plot.png"))

    return exp_dir, raw_df, gnss_df, estimate_df, metrics
