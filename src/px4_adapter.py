"""
PX4 ULog -> interfaces.py adapter.

Reads a .ulg file and produces ImuSample/GnssSample sequences per the
mapping documented in docs/px4_measured_topics.md.

This is the FIRST of two conversion steps (see interfaces.py's module
docstring for the full architecture):

    PX4 ULog
        -> [this module] ->
    ImuSample / GnssSample          (source-facing, interfaces.py)
        -> [not yet built] ->
    ImuMeasurement / GnssMeasurement (pipeline-facing, data_io.py)
        -> existing ekf.py / runner.py / benchmark.py, unchanged

Topic selection (see docs/px4_measured_topics.md §2 for rationale):
    IMU:  sensor_combined
    GNSS: vehicle_gps_position

Scope: 2D only. Drops z/down accel and x/y gyro components, per
docs/coordinate_frames.md's 2D-only scope. Does not perform the
lat/lon -> local north/east conversion - that belongs to the second
conversion step, since it requires a reference origin decision that
is not this module's concern.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.interfaces import GnssSample, ImuSample

IMU_TOPIC = "sensor_combined"
GNSS_TOPIC = "vehicle_gps_position"
ESTIMATOR_STATUS_FLAGS_TOPIC = "estimator_status_flags"
ATTITUDE_TOPIC = "vehicle_attitude"

_US_TO_NS = 1000
_CRITICAL_ESTIMATOR_STATUS_FIELDS = {
    "cs_constant_pos",
    "cs_fake_hgt",
    "cs_fake_pos",
    "cs_gnss_fault",
    "cs_gnss_hgt_fault",
    "cs_inertial_dead_reckoning",
    "cs_wind_dead_reckoning",
}
_DEGRADED_ESTIMATOR_STATUS_FIELDS = {
    "cs_ev_yaw_fault",
    "cs_gnss_yaw_fault",
    "cs_gps_yaw_fault",
    "cs_mag_fault",
    "cs_mag_field_disturbed",
    "cs_rng_fault",
    "cs_rng_stuck",
}


def _timestamp_ns(timestamp_us: int) -> int:
    """PX4 timestamps are microseconds since boot; internal convention is
    nanoseconds (docs/timestamp_contract.md §3)."""
    return int(timestamp_us) * _US_TO_NS


def load_imu_samples(ulog, topic: str = IMU_TOPIC, instance: int = 0) -> list[ImuSample]:
    """Extract ImuSample records from a PX4 ULog's sensor_combined topic.

    `ulog` is a pyulog.ULog instance (caller owns opening/closing the file
    so this module has no direct pyulog import-time dependency beyond the
    object itself, and is easy to test with a fake/stub ULog).
    """
    dataset = _find_dataset(ulog, topic, instance)
    if dataset is None:
        return []

    data = dataset.data
    n = len(data["timestamp"])
    samples = []
    for i in range(n):
        samples.append(
            ImuSample(
                timestamp_ns=_timestamp_ns(data["timestamp"][i]),
                accel_body_mps2=(
                    float(data["accelerometer_m_s2[0]"][i]),
                    float(data["accelerometer_m_s2[1]"][i]),
                ),
                gyro_z_radps=float(data["gyro_rad[2]"][i]),
                valid=True,
                sequence=i,
                source_topic=topic,
                source_instance=instance,
            )
        )
    return samples


def load_gnss_samples(ulog, topic: str = GNSS_TOPIC, instance: int = 0) -> list[GnssSample]:
    """Extract GnssSample records from a PX4 ULog's vehicle_gps_position topic."""
    dataset = _find_dataset(ulog, topic, instance)
    if dataset is None:
        return []

    data = dataset.data
    n = len(data["timestamp"])
    samples = []
    for i in range(n):
        samples.append(
            GnssSample(
                timestamp_ns=_timestamp_ns(data["timestamp"][i]),
                latitude_deg=float(data["latitude_deg"][i]),
                longitude_deg=float(data["longitude_deg"][i]),
                position_ne_m=None,  # geodetic conversion happens in the second stage
                velocity_ne_mps=(
                    float(data["vel_n_m_s"][i]),
                    float(data["vel_e_m_s"][i]),
                ),
                fix_type=int(data["fix_type"][i]),
                num_sats=int(data["satellites_used"][i]),
                hdop=float(data["hdop"][i]),
                vdop=float(data["vdop"][i]),
                valid=True,
                sequence=i,
                source_topic=topic,
                source_instance=instance,
            )
        )
    return samples


def load_attitude_rpy_df(ulog, topic: str = ATTITUDE_TOPIC, instance: int = 0) -> pd.DataFrame:
    """Extract roll/pitch/yaw (rad) from a PX4 ULog's vehicle_attitude
    quaternions.

    Returns a DataFrame with `timestamp_ns` (int64), `roll_rad`,
    `pitch_rad`, `yaw_rad` (float) columns, one row per published
    attitude sample. This is a reference/auxiliary stream, not part of
    ImuSample/GnssSample's frozen schema.

    Added 2026-08-25 while diagnosing why px4_conversion.py's yaw-only
    body->NED accel rotation didn't reduce (and slightly worsened) the
    EKF-vs-PX4 disagreement on a real full-yaw flight: sensor_combined's
    accel is raw, gravity-included specific force
    (docs/px4_raw_vs_fused.md), and yaw-only rotation ignores how
    roll/pitch project gravity onto the body forward/right axes whenever
    the vehicle isn't level - which any real translational maneuvering
    (banking turns) involves. roll_rad/pitch_rad let that be checked
    directly (see scripts/correlate_disagreement_with_attitude.py)
    without changing the rotation itself, which stays yaw-only for now.

    All three angles use the standard ZYX-Euler decomposition from a
    body->navigation quaternion (w,x,y,z order, PX4's q[0..3]), matching
    docs/coordinate_frames.md's yaw convention. pitch_rad's arcsin
    argument is clamped to [-1, 1] to absorb float error right at the
    ±90° gimbal-lock boundary.
    """
    dataset = _find_dataset(ulog, topic, instance)
    if dataset is None:
        return pd.DataFrame({
            "timestamp_ns": pd.Series(dtype="int64"),
            "roll_rad": pd.Series(dtype="float64"),
            "pitch_rad": pd.Series(dtype="float64"),
            "yaw_rad": pd.Series(dtype="float64"),
        })

    data = dataset.data
    n = len(data["timestamp"])
    timestamp_ns = np.asarray(data["timestamp"][:n], dtype=np.int64) * _US_TO_NS

    q0 = np.asarray(data["q[0]"][:n], dtype=float)
    q1 = np.asarray(data["q[1]"][:n], dtype=float)
    q2 = np.asarray(data["q[2]"][:n], dtype=float)
    q3 = np.asarray(data["q[3]"][:n], dtype=float)

    roll_rad = np.arctan2(2.0 * (q0 * q1 + q2 * q3), 1.0 - 2.0 * (q1**2 + q2**2))
    pitch_rad = np.arcsin(np.clip(2.0 * (q0 * q2 - q3 * q1), -1.0, 1.0))
    yaw_rad = np.arctan2(2.0 * (q0 * q3 + q1 * q2), 1.0 - 2.0 * (q2**2 + q3**2))

    return pd.DataFrame({
        "timestamp_ns": timestamp_ns,
        "roll_rad": roll_rad,
        "pitch_rad": pitch_rad,
        "yaw_rad": yaw_rad,
    })


def load_attitude_yaw_df(ulog, topic: str = ATTITUDE_TOPIC, instance: int = 0) -> pd.DataFrame:
    """Extract yaw (rad) from a PX4 ULog's vehicle_attitude quaternions.

    Returns a DataFrame with `timestamp_ns` (int64) and `yaw_rad` (float)
    columns, one row per published attitude sample. This is a reference/
    auxiliary stream, not part of ImuSample/GnssSample's frozen schema -
    it's consumed only by src/px4_conversion.py to rotate body-frame IMU
    accel into the world/NED frame the EKF assumes (see ekf.py's frame
    assumption docstring), not carried downstream as a sensor measurement
    in its own right.

    Thin wrapper around load_attitude_rpy_df, kept as its own function
    since it's the stable public contract px4_conversion.py and
    scripts/compare_against_px4.py already depend on - roll_rad/
    pitch_rad were added later (2026-08-25) for diagnostics only, not to
    change what the rotation pipeline consumes.
    """
    rpy = load_attitude_rpy_df(ulog, topic=topic, instance=instance)
    return rpy[["timestamp_ns", "yaw_rad"]]


def _find_dataset(ulog, topic: str, instance: int):
    """Find a specific topic+instance in a pyulog ULog's data_list."""
    for d in ulog.data_list:
        if d.name == topic and d.multi_id == instance:
            return d
    return None


def _derive_px4_estimator_state(flag_values: dict[str, bool]) -> tuple[str, list[str]]:
    """Map PX4 estimator-status booleans into the project's trust states."""
    critical_flags = sorted(
        name for name, value in flag_values.items()
        if value and (
            name.startswith("fs_")
            or name.startswith("reject_")
            or name in _CRITICAL_ESTIMATOR_STATUS_FIELDS
        )
    )
    degraded_flags = sorted(
        name for name, value in flag_values.items()
        if value and name in _DEGRADED_ESTIMATOR_STATUS_FIELDS
    )

    if critical_flags:
        return "UNTRUSTED", critical_flags + degraded_flags
    if degraded_flags:
        return "DEGRADED", degraded_flags
    return "TRUSTED", []


def load_estimator_status_flags_df(
    ulog,
    t0_ns: int,
    topic: str = ESTIMATOR_STATUS_FLAGS_TOPIC,
    instance: int = 0,
) -> pd.DataFrame:
    """Load PX4 estimator_status_flags and derive a comparable trust state.

    PX4 publishes many control-state booleans whose "true" value is healthy
    (for example, "GPS fusion enabled"), so this loader only treats a narrow
    subset of known fault/reject/dead-reckoning flags as alert-worthy.
    """
    dataset = _find_dataset(ulog, topic, instance)
    if dataset is None:
        return pd.DataFrame(
            columns=["t", "px4_state", "px4_alert", "px4_active_flags"]
        )

    data = dataset.data
    n = len(data["timestamp"])
    timestamp_ns = np.asarray(data["timestamp"][:n], dtype=np.int64) * _US_TO_NS
    t = (timestamp_ns - t0_ns) * 1e-9

    flag_columns = sorted(
        name for name in data
        if name.startswith(("cs_", "fs_", "reject_"))
    )

    rows: list[dict[str, object]] = []
    for i in range(n):
        row = {"t": float(t[i])}
        flag_values = {}
        for name in flag_columns:
            value = bool(data[name][i])
            row[name] = value
            flag_values[name] = value

        px4_state, active_flags = _derive_px4_estimator_state(flag_values)
        row["px4_state"] = px4_state
        row["px4_alert"] = px4_state != "TRUSTED"
        row["px4_active_flags"] = "|".join(active_flags)
        rows.append(row)

    return pd.DataFrame(rows)


def load_local_position_df(
    ulog,
    topic: str,
    t0_ns: int,
    instance: int = 0,
    require_valid: bool = True,
    include_velocity: bool = False,
) -> pd.DataFrame:
    """Load a PX4 local-position-shaped topic (x/y already in local NED
    metres, no geodetic conversion needed) into a (t, x, y) DataFrame with
    t relative to t0_ns.

    Covers both vehicle_local_position_groundtruth (SITL-only simulated
    truth) and vehicle_local_position (PX4's own fused navigation
    estimate) - both topics share this x/y/xy_valid field shape. This is
    a REFERENCE loader for comparison purposes, not part of the sensor
    ingestion pipeline (px4_adapter's ImuSample/GnssSample) - these
    topics are not measurements our estimator consumes, they're what we
    compare our estimator's output against.

    require_valid=True (default) drops rows where PX4's own xy_valid
    flag is 0 (e.g. before its EKF has converged at cold start) - doesn't
    apply to groundtruth in practice since simulated truth is valid from
    t=0, but the flag is filtered consistently for both topic types.

    include_velocity=False (default) keeps the original (t, x, y) column
    contract exactly - existing callers/tests are unaffected. When True,
    adds vx/vy columns (needed by src.runner's ULog-replay path, which
    computes velocity error the same way the synthetic pipeline does).
    Both vehicle_local_position and vehicle_local_position_groundtruth
    publish vx/vy; if a topic somehow lacks them, they're filled with
    0.0 rather than raising, since velocity error would simply read as
    unavailable/zero rather than break position-only callers.
    """
    dataset = _find_dataset(ulog, topic, instance)
    if dataset is None:
        raise ValueError(f"Topic {topic!r} (instance {instance}) not found in log")

    data = dataset.data
    n = len(data["timestamp"])

    timestamp_ns = np.asarray(data["timestamp"][:n], dtype=np.int64) * _US_TO_NS
    t = (timestamp_ns - t0_ns) * 1e-9

    columns = {
        "t": t,
        "x": np.asarray(data["x"][:n], dtype=float),
        "y": np.asarray(data["y"][:n], dtype=float),
    }
    if include_velocity:
        columns["vx"] = np.asarray(data["vx"][:n], dtype=float) if "vx" in data else np.zeros(n)
        columns["vy"] = np.asarray(data["vy"][:n], dtype=float) if "vy" in data else np.zeros(n)

    df = pd.DataFrame(columns)

    if require_valid and "xy_valid" in data:
        valid_mask = np.asarray(data["xy_valid"][:n]).astype(bool)
        df = df[valid_mask].reset_index(drop=True)

    return df
