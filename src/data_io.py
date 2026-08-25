"""
Shared data schema for nav-integrity.

Everyone's code (simulator, EKF, integrity monitor, PX4 adapter) reads and
writes these shapes. Keep this file the single source of truth for field
names and units so Week 3's PX4 ingestion doesn't require rewriting Week 1
code.

Convention: NED-derived horizontal frame (per docs/coordinate_frames.md),
matching PX4's local frame. x=north, y=east. This project is 2D-only for
now (no z/down component tracked) - see docs/coordinate_frames.md for the
full rationale and the body-frame/yaw conventions.

Units:
  time      seconds, monotonic, float64
  position  metres, local NED-derived horizontal frame (x=north, y=east)
  velocity  m/s, same frame
  accel     m/s^2, body frame
  gyro      rad/s, body frame
  gnss pos  metres, local NED-derived horizontal frame (converted upstream from lat/lon)
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass

import pandas as pd


@dataclass
class TrajectoryPoint:
    t: float
    true_x: float  # north, metres
    true_y: float  # east, metres
    true_vx: float
    true_vy: float


@dataclass
class ImuMeasurement:
    t: float
    # accel, world/NED frame, m/s^2 (see ekf.py's frame assumption docstring -
    # callers must rotate body-frame accel into NED before constructing this)
    ax: float
    ay: float
    gz: float = 0.0  # yaw rate, rad/s (optional in 2D-first phase)


@dataclass
class GnssMeasurement:
    t: float
    x: float  # measured position, metres, NED-derived (north)
    y: float  # measured position, metres, NED-derived (east)
    valid: bool = True
    hdop: float = 1.0
    sat_count: int = 12


@dataclass
class EstimateResult:
    t: float
    est_x: float
    est_y: float
    est_vx: float
    est_vy: float
    cov_trace: float          # scalar summary of position covariance
    innovation_norm: float    # normalized innovation at this step (nan if no update)
    state: str = "TRUSTED"    # TRUSTED / DEGRADED / UNTRUSTED / LOST
    reason: str = ""


def save_experiment(
    experiment_dir: str,
    config: dict,
    raw_df: pd.DataFrame,
    estimate_df: pd.DataFrame,
    metrics: dict,
) -> None:
    """Write the standard experiment output contract to disk."""
    os.makedirs(experiment_dir, exist_ok=True)
    with open(os.path.join(experiment_dir, "config.json"), "w") as f:
        json.dump(config, f, indent=2)
    raw_df.to_csv(os.path.join(experiment_dir, "raw_data.csv"), index=False)
    estimate_df.to_csv(os.path.join(experiment_dir, "estimate.csv"), index=False)
    with open(os.path.join(experiment_dir, "metrics.json"), "w") as f:
        json.dump(metrics, f, indent=2)


def load_experiment(experiment_dir: str):
    with open(os.path.join(experiment_dir, "config.json")) as f:
        config = json.load(f)
    raw_df = pd.read_csv(os.path.join(experiment_dir, "raw_data.csv"))
    estimate_df = pd.read_csv(os.path.join(experiment_dir, "estimate.csv"))
    with open(os.path.join(experiment_dir, "metrics.json")) as f:
        metrics = json.load(f)
    return config, raw_df, estimate_df, metrics


def latest_experiment_dir(base_dir: str = "experiments") -> str:
    """Return the most recently created experiment directory."""
    candidates = [
        os.path.join(base_dir, d)
        for d in os.listdir(base_dir)
        if os.path.isdir(os.path.join(base_dir, d))
    ]
    if not candidates:
        raise FileNotFoundError("No experiments found. Run `make simulate` first.")
    return max(candidates, key=os.path.getmtime)
