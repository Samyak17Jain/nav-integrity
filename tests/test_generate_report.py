"""Tests for scripts/generate_report.py."""
import importlib.util
import os
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_SPEC = importlib.util.spec_from_file_location(
    "generate_report",
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "generate_report.py"),
)
generate_report = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(generate_report)

from src.runner import run_experiment  # noqa: E402


def _sample_table() -> pd.DataFrame:
    return pd.DataFrame([
        {
            "scenario": "healthy", "fault_type": "none", "final_state": "TRUSTED",
            "detected": None, "detection_time_s": None, "false_alarm": False,
            "recovery_time_s": None, "precision": None, "recall": None,
            "false_alarm_rate": 0.0, "rmse_pos_m": 0.806123, "max_pos_error_m": 3.23,
            "rmse_vel_mps": 0.806,
        },
        {
            "scenario": "gnss_dropout_5s", "fault_type": "gnss_dropout", "final_state": "TRUSTED",
            "detected": True, "detection_time_s": 0.82, "false_alarm": False,
            "recovery_time_s": 0.0, "precision": 1.0, "recall": 0.833,
            "false_alarm_rate": 0.0, "rmse_pos_m": 0.806, "max_pos_error_m": 3.23,
            "rmse_vel_mps": 0.806,
        },
    ])


def test_markdown_table_renders_header_and_rows():
    df = pd.DataFrame({"a": [1, 2], "b": ["x", None]})
    md = generate_report._markdown_table(df)

    lines = md.splitlines()
    assert lines[0] == "| a | b |"
    assert lines[1] == "| --- | --- |"
    assert lines[2] == "| 1 | x |"
    assert lines[3] == "| 2 |  |"  # NaN renders as empty, not "nan" or "None"


def test_render_markdown_counts_detected_and_false_alarms_correctly():
    table = _sample_table()
    report = generate_report.render_markdown(table, plot_path=None)

    assert "Scenarios benchmarked: 2 (1 fault scenarios, 1 healthy/no-fault)" in report
    assert "Faults flagged (state left TRUSTED): 1" in report
    assert "False alarms" in report and "): 0" in report
    assert "px4_comparison.md" in report  # real-log validation callout present
    assert "gnss_dropout_5s" in report


def test_render_markdown_rounds_long_floats():
    table = _sample_table()
    report = generate_report.render_markdown(table, plot_path=None)

    assert "0.806123" not in report
    assert "0.806" in report


def test_load_or_build_benchmark_run_all_builds_fresh_table(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    run_experiment(scenario_name="healthy", experiment_id="healthy_run")

    table = generate_report.load_or_build_benchmark(
        benchmark_csv="reports/benchmark_latest.csv",
        run_all=False,
        experiments_dir="experiments",
    )

    assert len(table) == 1
    assert table.iloc[0]["scenario"] == "healthy"
    assert os.path.isfile("reports/benchmark_latest.csv")


def test_load_or_build_benchmark_raises_with_no_experiments(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    with pytest.raises(SystemExit):
        generate_report.load_or_build_benchmark(
            benchmark_csv="reports/benchmark_latest.csv",
            run_all=False,
            experiments_dir="experiments",
        )


def test_plot_scenario_comparison_writes_file(tmp_path):
    out_path = tmp_path / "scenario_comparison.png"
    generate_report.plot_scenario_comparison(_sample_table(), str(out_path))

    assert out_path.is_file()
