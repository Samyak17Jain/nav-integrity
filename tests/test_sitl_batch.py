"""Tests for scripts/run_sitl_batch.py.

run_one_sitl_instance actually launches PX4 - not exercised here (no
build available in CI/dev). Instead these tests cover the parts that
are genuinely "plumbing": finding the newest log after a cutoff, and
run_batch's archiving/manifest/summary logic, by monkeypatching
run_one_sitl_instance to produce a fake .ulg-sized file instead of a
real SITL process.
"""
import csv
import importlib.util
import json
import os
import sys
import tempfile
import time
from pathlib import Path

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_SPEC = importlib.util.spec_from_file_location(
    "run_sitl_batch",
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "run_sitl_batch.py"),
)
run_sitl_batch = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(run_sitl_batch)


@pytest.fixture
def tmp_dir():
    d = tempfile.mkdtemp()
    yield Path(d)
    import shutil
    shutil.rmtree(d, ignore_errors=True)


def test_newest_ulog_picks_most_recent_after_cutoff(tmp_dir):
    logs_root = tmp_dir / "logs" / "2026-08-19"
    logs_root.mkdir(parents=True)

    old = logs_root / "old.ulg"
    old.write_bytes(b"old")
    cutoff = time.time()
    time.sleep(0.05)
    newer = logs_root / "newer.ulg"
    newer.write_bytes(b"newer")

    result = run_sitl_batch._newest_ulog(tmp_dir / "logs", cutoff)
    assert result == newer


def test_newest_ulog_returns_none_when_nothing_matches(tmp_dir):
    assert run_sitl_batch._newest_ulog(tmp_dir / "does_not_exist", time.time()) is None

    logs_root = tmp_dir / "logs"
    logs_root.mkdir()
    (logs_root / "too_old.ulg").write_bytes(b"x")
    assert run_sitl_batch._newest_ulog(logs_root, time.time() + 10) is None


def test_run_batch_archives_logs_and_writes_manifest(monkeypatch, tmp_dir):
    fake_log_dir = tmp_dir / "fake_px4_logs"
    fake_log_dir.mkdir()

    def _fake_run_one(px4_dir, target, duration_s, run_index):
        p = fake_log_dir / f"src_run{run_index}.ulg"
        p.write_bytes(f"fake ulog contents {run_index}".encode())
        return p

    monkeypatch.setattr(run_sitl_batch, "run_one_sitl_instance", _fake_run_one)

    batch_dir = run_sitl_batch.run_batch(
        px4_dir="/unused",
        target="none_iris",
        n_runs=3,
        duration_s=1.0,
        output_root=str(tmp_dir / "datasets_sitl"),
        run_pipeline=False,
    )

    batch_path = Path(batch_dir)
    assert (batch_path / "run_01.ulg").exists()
    assert (batch_path / "run_02.ulg").exists()
    assert (batch_path / "run_03.ulg").exists()
    assert not (batch_path / "summary.csv").exists()  # run_pipeline was False

    manifest = json.loads((batch_path / "manifest.json").read_text())
    assert manifest["n_runs"] == 3
    assert len(manifest["runs"]) == 3
    assert manifest["runs"][0]["run_index"] == 1
    assert manifest["runs"][0]["archived_path"].endswith("run_01.ulg")


def test_run_batch_with_run_pipeline_writes_summary(monkeypatch, tmp_dir):
    fake_log_dir = tmp_dir / "fake_px4_logs"
    fake_log_dir.mkdir()

    def _fake_run_one(px4_dir, target, duration_s, run_index):
        p = fake_log_dir / f"src_run{run_index}.ulg"
        p.write_bytes(b"fake")
        return p

    def _fake_run_experiment_from_ulog(ulog_path, output_root, experiment_id):
        return (
            f"{output_root}/{experiment_id}",
            None, None, None,
            {"rmse_pos_m": 0.05, "n_matched_to_reference": 100, "n_estimate_rows": 120},
        )

    monkeypatch.setattr(run_sitl_batch, "run_one_sitl_instance", _fake_run_one)

    # run_batch does a deferred `from src.runner import run_experiment_from_ulog`
    # inside the loop, so patch it where it will actually be looked up.
    import src.runner as runner_module
    monkeypatch.setattr(runner_module, "run_experiment_from_ulog", _fake_run_experiment_from_ulog)

    batch_dir = run_sitl_batch.run_batch(
        px4_dir="/unused",
        target="none_iris",
        n_runs=2,
        duration_s=1.0,
        output_root=str(tmp_dir / "datasets_sitl"),
        run_pipeline=True,
    )

    batch_path = Path(batch_dir)
    summary_path = batch_path / "summary.csv"
    assert summary_path.exists()

    with open(summary_path, newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 2
    assert rows[0]["rmse_pos_m"] == "0.05"
    assert rows[0]["n_matched_to_reference"] == "100"

    manifest = json.loads((batch_path / "manifest.json").read_text())
    assert manifest["runs"][0]["metrics"]["rmse_pos_m"] == 0.05


def test_run_batch_continues_after_one_run_pipeline_failure(monkeypatch, tmp_dir):
    fake_log_dir = tmp_dir / "fake_px4_logs"
    fake_log_dir.mkdir()

    def _fake_run_one(px4_dir, target, duration_s, run_index):
        p = fake_log_dir / f"src_run{run_index}.ulg"
        p.write_bytes(b"fake")
        return p

    def _flaky_run_experiment_from_ulog(ulog_path, output_root, experiment_id):
        if "run01" in experiment_id:
            raise ValueError("no rows matched reference topic")
        return (f"{output_root}/{experiment_id}", None, None, None, {"rmse_pos_m": 0.1})

    monkeypatch.setattr(run_sitl_batch, "run_one_sitl_instance", _fake_run_one)
    import src.runner as runner_module
    monkeypatch.setattr(runner_module, "run_experiment_from_ulog", _flaky_run_experiment_from_ulog)

    batch_dir = run_sitl_batch.run_batch(
        px4_dir="/unused", target="none_iris", n_runs=2, duration_s=1.0,
        output_root=str(tmp_dir / "datasets_sitl"), run_pipeline=True,
    )

    manifest = json.loads((Path(batch_dir) / "manifest.json").read_text())
    assert "pipeline_error" in manifest["runs"][0]
    assert "metrics" in manifest["runs"][1]
