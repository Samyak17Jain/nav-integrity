"""
PX4 -> future integrity-monitor mapping.

This is intentionally a small, dependency-free mapping layer for Week 3.
It does not implement an EKF or navigation algorithm.

Final internal field names and frame conventions remain team/TBD items.

GNSS fields are sourced from `vehicle_gps_position`, not `sensor_gps`
(resolved 2026-08-26 - see docs/px4_topic_mapping.md §4): this is the
topic src/px4_adapter.py already uses for the real estimator pipeline,
and docs/px4_measured_topics.md §5 confirms from real log data that it
carries every field this mapping needs (hdop, vdop, fix_type,
satellites_used, jamming_state, spoofing_state, vel_ned_valid).
"""

from dataclasses import dataclass
from typing import Any, Mapping, Optional


@dataclass(frozen=True)
class FieldSpec:
    topic: str
    source_field: str
    internal_field: str
    unit: str
    note: str = ""


FIELD_MAP = (
    FieldSpec("sensor_combined", "timestamp", "imu_timestamp_us", "us"),
    FieldSpec("sensor_combined", "gyro_integral_dt", "imu_gyro_dt_us", "us"),
    FieldSpec(
        "sensor_combined",
        "accelerometer_integral_dt",
        "imu_accel_dt_us",
        "us",
    ),
    FieldSpec(
        "sensor_combined",
        "gyro_clipping",
        "imu_gyro_clip",
        "flag",
    ),
    FieldSpec(
        "sensor_combined",
        "accelerometer_clipping",
        "imu_accel_clip",
        "flag",
    ),
    FieldSpec("vehicle_gps_position", "timestamp", "gnss_timestamp_us", "us"),
    FieldSpec("vehicle_gps_position", "fix_type", "gnss_fix_type", "enum"),
    FieldSpec(
        "vehicle_gps_position",
        "satellites_used",
        "gnss_satellites",
        "count",
    ),
    FieldSpec("vehicle_gps_position", "hdop", "gnss_hdop", "unitless"),
    FieldSpec("vehicle_gps_position", "vdop", "gnss_vdop", "unitless"),
    FieldSpec("vehicle_gps_position", "eph", "gnss_eph_m", "m"),
    FieldSpec("vehicle_gps_position", "epv", "gnss_epv_m", "m"),
    FieldSpec(
        "vehicle_gps_position",
        "jamming_state",
        "gnss_jamming_state",
        "enum",
    ),
    FieldSpec(
        "vehicle_gps_position",
        "spoofing_state",
        "gnss_spoofing_state",
        "enum",
    ),
    FieldSpec(
        "vehicle_gps_position",
        "vel_ned_valid",
        "gnss_vel_ned_valid",
        "bool",
    ),
    FieldSpec(
        "vehicle_attitude",
        "timestamp",
        "attitude_timestamp_us",
        "us",
    ),
    FieldSpec(
        "vehicle_attitude",
        "timestamp_sample",
        "attitude_sample_timestamp_us",
        "us",
    ),
    FieldSpec(
        "vehicle_local_position",
        "timestamp",
        "local_pos_timestamp_us",
        "us",
    ),
    FieldSpec(
        "vehicle_local_position",
        "timestamp_sample",
        "local_pos_sample_timestamp_us",
        "us",
    ),
    FieldSpec(
        "vehicle_local_position",
        "xy_valid",
        "local_xy_valid",
        "bool",
    ),
    FieldSpec(
        "vehicle_local_position",
        "z_valid",
        "local_z_valid",
        "bool",
    ),
    FieldSpec(
        "vehicle_local_position",
        "v_xy_valid",
        "local_vxy_valid",
        "bool",
    ),
    FieldSpec(
        "vehicle_local_position",
        "v_z_valid",
        "local_vz_valid",
        "bool",
    ),
    FieldSpec(
        "vehicle_local_position",
        "dead_reckoning",
        "local_dead_reckoning",
        "bool",
    ),
    FieldSpec(
        "estimator_innovations",
        "timestamp",
        "ekf_timestamp_us",
        "us",
    ),
    FieldSpec(
        "estimator_innovations",
        "timestamp_sample",
        "ekf_sample_timestamp_us",
        "us",
    ),
    FieldSpec(
        "estimator_innovations",
        "gps_hpos[0:1]",
        "gps_pos_innovation[2]",
        "source units",
        "Axis mapping must follow the team NED/frame contract.",
    ),
    FieldSpec(
        "estimator_innovations",
        "gps_hvel[0:1]",
        "gps_vel_innovation[2]",
        "source units",
        "Axis mapping must follow the team NED/frame contract.",
    ),
)


def map_fields(
    topic: str,
    row: Mapping[str, Any],
    *,
    include_missing: bool = False,
) -> dict[str, Any]:
    """
    Map fields for one PX4 topic into candidate internal names.

    Array fields such as gps_hpos[0:1] are intentionally not expanded here;
    their exact internal representation must be frozen by the team.
    """
    result: dict[str, Any] = {}

    for spec in FIELD_MAP:
        if spec.topic != topic:
            continue

        source = spec.source_field
        if source not in row:
            if include_missing:
                result[spec.internal_field] = None
            continue

        result[spec.internal_field] = row[source]

    return result


def timestamp_delta_us(previous_us: int, current_us: int) -> int:
    """Return current - previous timestamp in microseconds."""
    return int(current_us) - int(previous_us)


def timestamp_health(
    previous_us: Optional[int],
    current_us: int,
    expected_dt_us: int,
    tolerance_us: int,
) -> dict[str, Any]:
    """
    Classify a single timestamp transition.

    This is intentionally simple. Threshold policy is a team decision.
    """
    if previous_us is None:
        return {
            "valid": True,
            "dt_us": None,
            "duplicate": False,
            "out_of_order": False,
            "gap": False,
        }

    dt = timestamp_delta_us(previous_us, current_us)

    return {
        "valid": dt > 0,
        "dt_us": dt,
        "duplicate": dt == 0,
        "out_of_order": dt < 0,
        "gap": dt > expected_dt_us + tolerance_us,
    }
