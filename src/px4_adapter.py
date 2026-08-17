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

from src.interfaces import GnssSample, ImuSample

IMU_TOPIC = "sensor_combined"
GNSS_TOPIC = "vehicle_gps_position"

_US_TO_NS = 1000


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


def _find_dataset(ulog, topic: str, instance: int):
    """Find a specific topic+instance in a pyulog ULog's data_list."""
    for d in ulog.data_list:
        if d.name == topic and d.multi_id == instance:
            return d
    return None
