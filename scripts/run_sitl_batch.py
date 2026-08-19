"""
Automate repeated PX4 SITL runs (Week3, Person D: "Automate repeated
SITL runs").

Owns exactly the plumbing: launch N independent headless PX4 SITL
instances, collect the .ulg each one produces, archive them under a
timestamped batch directory with a manifest, and (optionally) feed each
collected log straight through run_experiment_from_ulog so a batch of N
runs turns into N benchmark rows without a manual step per log.

Deliberately does NOT script flight maneuvers (arm/takeoff/land) - that
crosses from "plumbing" into flight-profile decisions, outside D's
"never invents fault scenarios/thresholds" lane. Each run is PX4 SITL
idling on the ground for --duration seconds, same as the manual runs
docs/px4_measured_topics.md was built from - enough to produce a real
sensor_combined/vehicle_gps_position/vehicle_local_position_groundtruth
log at real PX4 rates. MAVSDK-based flown (not idle) batch runs are a
natural next layer on top of this if the team wants it - see
later-ideas.md rather than silently expanding scope here.

Requires a buildable PX4-Autopilot checkout (same prerequisite as the
manual runs in docs/px4_measured_topics.md). Point --px4-dir at it if
it's not at ~/PX4-Autopilot.

Usage:
  python scripts/run_sitl_batch.py --runs 5 --duration 30
  python scripts/run_sitl_batch.py --runs 5 --duration 30 --run-pipeline

Run this from the repo root (so `from src.runner import ...` resolves
without needing PYTHONPATH=. set manually) - the sys.path.insert below
also covers running it from elsewhere.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

DEFAULT_PX4_DIR = os.path.expanduser("~/PX4-Autopilot")
DEFAULT_TARGET = "none_iris"  # headless, no Gazebo - fastest for batch runs


def _newest_ulog(logs_root: Path, since: float) -> Path | None:
    """PX4 (this checkout, confirmed by manual `make px4_sitl gz_x500`
    inspection) writes logs to build/px4_sitl_default/rootfs/log/<date>/
    <time>.ulg - not build/<target>/logs/ as a naive reading of the
    Makefile targets would suggest, and the same rootfs/log/ path is used
    regardless of --target (gz_x500 and none_iris both build into
    px4_sitl_default here; only the runtime sim model differs). Finds the
    newest log created at/after `since` (this run's start time), rather
    than assuming a fixed filename or parsing PX4's stdout."""
    if not logs_root.exists():
        return None
    candidates = [p for p in logs_root.rglob("*.ulg") if p.stat().st_mtime >= since]
    if not candidates:
        return None
    return max(candidates, key=lambda p: p.stat().st_mtime)


def run_one_sitl_instance(
    px4_dir: str,
    target: str,
    duration_s: float,
    run_index: int,
) -> Path:
    """Launch one headless PX4 SITL instance, let it run for duration_s
    seconds, then terminate it cleanly so the log gets flushed, and
    return the path to the .ulg it produced.

    `make px4_sitl <target>` execs down into a detached px4 daemon (plus
    its own simulator_mavlink child) that does NOT stay in the `make`
    process's process group in every case observed on this checkout -
    a plain proc.terminate()/kill() on the `make` subprocess can leave
    the real px4 binary running as an orphan (confirmed manually: it
    survived `timeout 60 make px4_sitl ...` and had to be pkilled by
    hand). Launching with start_new_session=True puts the whole
    make->cmake->px4->simulator_mavlink tree in one process group, so
    os.killpg reaches all of it, not just the immediate child.
    """
    logs_root = Path(px4_dir) / "build" / "px4_sitl_default" / "rootfs" / "log"
    alt_logs_root = Path(px4_dir) / "build" / f"px4_sitl_{target}" / "rootfs" / "log"

    start = time.time()
    env = dict(os.environ, HEADLESS="1", PX4_SIM_SPEED_FACTOR="1")

    print(f"[run {run_index}] launching PX4 SITL ({target}, headless)...")
    proc = subprocess.Popen(
        ["make", "px4_sitl", target],
        cwd=px4_dir,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )

    try:
        time.sleep(duration_s)
    finally:
        print(f"[run {run_index}] stopping PX4 SITL (letting it flush the log)...")
        _terminate_process_group(proc)

    time.sleep(2)  # give the log writer a moment to close the file after shutdown

    ulog = _newest_ulog(logs_root, start) or _newest_ulog(alt_logs_root, start)
    if ulog is None:
        raise RuntimeError(
            f"[run {run_index}] no .ulg produced under {logs_root} or "
            f"{alt_logs_root} - check PX4 actually started (stdout/stderr "
            "were suppressed; rerun `make px4_sitl {target}` manually in "
            f"{px4_dir} to see why if this keeps happening, and check "
            "`ps aux | grep px4` for stale processes left over from a "
            "previous killed run holding the instance lock)."
        )
    print(f"[run {run_index}] collected {ulog.name} ({ulog.stat().st_size / 1e6:.1f} MB)")
    return ulog


def _terminate_process_group(proc: subprocess.Popen) -> None:
    """Kill the whole process group started_new_session put proc in -
    reaches detached px4/simulator_mavlink children, not just `make`."""
    try:
        pgid = os.getpgid(proc.pid)
    except ProcessLookupError:
        return  # already exited

    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(pgid, sig)
        except ProcessLookupError:
            return
        try:
            proc.wait(timeout=10)
            return
        except subprocess.TimeoutExpired:
            continue  # escalate to SIGKILL on the next loop iteration


def run_batch(
    px4_dir: str,
    target: str,
    n_runs: int,
    duration_s: float,
    output_root: str,
    run_pipeline: bool,
) -> str:
    batch_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    batch_dir = Path(output_root) / f"batch_{batch_id}"
    batch_dir.mkdir(parents=True, exist_ok=True)

    manifest: list[dict[str, Any]] = []
    for i in range(1, n_runs + 1):
        ulog_src = run_one_sitl_instance(px4_dir, target, duration_s, i)
        ulog_dst = batch_dir / f"run_{i:02d}.ulg"
        shutil.copy2(ulog_src, ulog_dst)

        entry: dict[str, Any] = {
            "run_index": i,
            "source_path": str(ulog_src),
            "archived_path": str(ulog_dst),
            "size_bytes": ulog_dst.stat().st_size,
        }

        if run_pipeline:
            # Deferred import: keeps this script runnable (SITL launch +
            # archiving) even where the estimator's dependencies aren't
            # installed, and matches run_experiment_from_ulog's own
            # lazy-pyulog-import reasoning in src/runner.py.
            from src.runner import run_experiment_from_ulog
            try:
                exp_dir, _, _, _, metrics = run_experiment_from_ulog(
                    str(ulog_dst),
                    output_root="experiments",
                    experiment_id=f"sitl_batch_{batch_id}_run{i:02d}",
                )
                entry["experiment_dir"] = exp_dir
                entry["metrics"] = metrics
                print(f"[run {i}] rmse_pos_m: {metrics.get('rmse_pos_m', 'n/a')}")
            except Exception as exc:  # noqa: BLE001 - report, don't abort the batch
                entry["pipeline_error"] = str(exc)
                print(f"[run {i}] pipeline failed: {exc}", file=sys.stderr)

        manifest.append(entry)

    (batch_dir / "manifest.json").write_text(json.dumps({
        "batch_id": batch_id,
        "target": target,
        "n_runs": n_runs,
        "duration_s": duration_s,
        "runs": manifest,
    }, indent=2))

    if run_pipeline:
        summary_path = batch_dir / "summary.csv"
        with open(summary_path, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["run_index", "rmse_pos_m", "n_matched_to_reference", "n_estimate_rows"])
            for entry in manifest:
                m = entry.get("metrics", {})
                writer.writerow([
                    entry["run_index"],
                    m.get("rmse_pos_m", ""),
                    m.get("n_matched_to_reference", ""),
                    m.get("n_estimate_rows", ""),
                ])
        print(f"\nBatch summary: {summary_path}")

    print(f"\nBatch complete: {batch_dir} ({n_runs} runs)")
    return str(batch_dir)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=5, help="Number of SITL instances to run.")
    parser.add_argument("--duration", type=float, default=30.0, help="Seconds each SITL instance runs before being stopped.")
    parser.add_argument("--target", default=DEFAULT_TARGET, help="PX4 make target, e.g. none_iris (fast, headless) or gz_x500 (visual sim).")
    parser.add_argument("--px4-dir", default=DEFAULT_PX4_DIR, help="Path to a buildable PX4-Autopilot checkout.")
    parser.add_argument("--output-root", default="datasets/sitl", help="Where to archive collected logs.")
    parser.add_argument("--run-pipeline", action="store_true", help="Also run each collected log through run_experiment_from_ulog immediately.")
    args = parser.parse_args()

    run_batch(
        px4_dir=args.px4_dir,
        target=args.target,
        n_runs=args.runs,
        duration_s=args.duration,
        output_root=args.output_root,
        run_pipeline=args.run_pipeline,
    )


if __name__ == "__main__":
    main()
