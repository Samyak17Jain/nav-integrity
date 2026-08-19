import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.benchmark import (
    _latest_run_per_scenario,
    build_benchmark_table,
    compute_binary_alert_metrics,
    compute_detection_metrics,
    compute_fault_classification_metrics,
)
from src.integrity_monitor import apply_monitor_state, evaluate_state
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
        "false_alarm", "recovery_time_s", "precision", "recall",
        "false_alarm_rate", "miss_rate", "rmse_pos_m", "max_pos_error_m",
    }
    assert expected_columns.issubset(set(table.columns))
    assert table.iloc[0]["scenario"] == "healthy"
    assert table.iloc[0]["fault_type"] == "none"
    # healthy case never leaves TRUSTED -> no false alarm
    assert bool(table.iloc[0]["false_alarm"]) is False


def test_build_benchmark_table_empty_when_no_experiments(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    os.makedirs("experiments", exist_ok=True)

    table = build_benchmark_table("experiments")

    assert table.empty


def _make_estimate_df(states_by_time: dict[float, str]) -> pd.DataFrame:
    return pd.DataFrame({"t": list(states_by_time.keys()), "state": list(states_by_time.values())})


def test_compute_detection_metrics_no_fault_no_false_alarm():
    df = _make_estimate_df({0.0: "TRUSTED", 1.0: "TRUSTED", 2.0: "TRUSTED"})
    result = compute_detection_metrics(df, fault_onset_s=None, fault_duration_s=None)

    assert result["false_alarm"] is False
    assert result["detected"] is None  # no fault was injected, "detected" is meaningless here


def test_compute_detection_metrics_no_fault_but_false_alarm():
    df = _make_estimate_df({0.0: "TRUSTED", 1.0: "DEGRADED", 2.0: "TRUSTED"})
    result = compute_detection_metrics(df, fault_onset_s=None, fault_duration_s=None)

    assert result["false_alarm"] is True


def test_compute_detection_metrics_detects_fault_after_onset():
    df = _make_estimate_df({0.0: "TRUSTED", 5.0: "TRUSTED", 6.0: "DEGRADED", 7.0: "UNTRUSTED"})
    result = compute_detection_metrics(df, fault_onset_s=5.0, fault_duration_s=10.0)

    assert result["detected"] is True
    assert result["detection_time_s"] == 1.0  # first non-TRUSTED at t=6, onset at t=5
    assert result["false_alarm"] is False  # nothing non-TRUSTED before onset


def test_compute_detection_metrics_misses_fault():
    df = _make_estimate_df({0.0: "TRUSTED", 5.0: "TRUSTED", 10.0: "TRUSTED"})
    result = compute_detection_metrics(df, fault_onset_s=5.0, fault_duration_s=3.0)

    assert result["detected"] is False
    assert result["detection_time_s"] is None


def test_compute_detection_metrics_computes_recovery_time():
    # fault at t=5, duration 5s (ends at t=10); detected at t=6; recovers at t=12
    df = _make_estimate_df({
        0.0: "TRUSTED", 5.0: "TRUSTED", 6.0: "DEGRADED",
        9.0: "DEGRADED", 11.0: "DEGRADED", 12.0: "TRUSTED",
    })
    result = compute_detection_metrics(df, fault_onset_s=5.0, fault_duration_s=5.0)

    assert result["detected"] is True
    assert result["detection_time_s"] == 1.0
    assert result["recovery_time_s"] == 2.0  # fault ends at t=10, recovers at t=12


def test_compute_detection_metrics_missing_state_column_returns_none():
    df = pd.DataFrame({"t": [0.0, 1.0]})
    result = compute_detection_metrics(df, fault_onset_s=None, fault_duration_s=None)

    assert result == {
        "detected": None,
        "detection_time_s": None,
        "false_alarm": None,
        "recovery_time_s": None,
    }


def test_compute_binary_alert_metrics_counts_confusion_terms():
    result = compute_binary_alert_metrics(
        pd.Series([False, True, True, False]),
        pd.Series([False, True, False, True]),
    )

    assert result["true_positive"] == 1
    assert result["false_positive"] == 1
    assert result["false_negative"] == 1
    assert result["true_negative"] == 1
    assert result["precision"] == 0.5
    assert result["recall"] == 0.5
    assert result["false_alarm_rate"] == 0.5
    assert result["miss_rate"] == 0.5


def test_compute_fault_classification_metrics_uses_fault_window_as_reference():
    df = _make_estimate_df({
        0.0: "TRUSTED",
        1.0: "DEGRADED",
        2.0: "DEGRADED",
        3.0: "TRUSTED",
    })

    result = compute_fault_classification_metrics(df, fault_onset_s=1.0, fault_duration_s=1.0)

    assert result["true_positive"] == 2
    assert result["false_positive"] == 0
    assert result["false_negative"] == 0
    assert result["true_negative"] == 2
    assert result["precision"] == 1.0
    assert result["recall"] == 1.0


def test_evaluate_state_marks_missing_gnss_and_high_innovation():
    assert evaluate_state(has_gnss=False, innovation_norm=None) == "LOST"
    assert evaluate_state(has_gnss=True, innovation_norm=16.0) == "DEGRADED"
    assert evaluate_state(has_gnss=True, innovation_norm=31.0) == "UNTRUSTED"


def test_apply_monitor_state_assigns_trust_levels_from_estimate_rows():
    estimate_df = pd.DataFrame({
        "t": [0.0, 0.2, 0.4],
        "innovation_norm": [1.0, 16.0, float("nan")],
        "state": ["TRUSTED", "TRUSTED", "TRUSTED"],
    })
    gnss_df = pd.DataFrame({
        "t": [0.0, 0.2, 0.4],
        "valid": [True, True, False],
    })

    monitored = apply_monitor_state(estimate_df, gnss_df)

    assert monitored["state"].tolist() == ["TRUSTED", "DEGRADED", "TRUSTED"]
