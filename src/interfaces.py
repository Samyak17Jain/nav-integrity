"""
Internal PX4-facing sensor interfaces (Week 1 draft).

Defines the frozen dataclasses described in docs/internal_interfaces.md -
the target schema for Week 3's PX4/ULog adapter.

ARCHITECTURE DECISION (locked): this module and src/data_io.py are both
kept, layered, not merged into one schema.
  - src/data_io.py's ImuMeasurement/GnssMeasurement remain what
    simulator.py/ekf.py/runner.py/benchmark.py actually run on. No changes
    needed there for Weeks 1-2.
  - This module (ImuSample/GnssSample) is the ingestion-boundary schema
    for real PX4/ULog data in Week 3 - richer on purpose (provenance,
    stream health, frozen/immutable) because real sensor data needs that
    and synthetic data doesn't.
  - The Week 3 PX4 adapter converts ImuSample/GnssSample -> data_io.py's
    ImuMeasurement/GnssMeasurement at the boundary. Nothing downstream of
    that conversion (EKF, runner, benchmark) needs to change.
  - Owned jointly by Person D (integration) and Person H (sensor
    contract) when Week 3 adapter work starts.

Convention: NED-derived horizontal frame (x=north, y=east), consistent
with docs/coordinate_frames.md and data_io.py.
"""

from dataclasses import dataclass
from typing import Optional, Tuple

Vector2 = Tuple[float, float]


@dataclass(frozen=True)
class ImuSample:
    timestamp_ns: int
    accel_body_mps2: Vector2  # [forward, right], body frame
    gyro_z_radps: float       # yaw rate
    # body Z axis (down, FRD), added 2026-08-25: a correct body->NED
    # rotation by quaternion (not just yaw) needs all three body-frame
    # accel components - the down component mixes into north/east
    # whenever there's roll/pitch (see src/px4_conversion.py). Default
    # 0.0 keeps existing 2D-only callers/tests (synthetic data, older
    # fixtures) working unchanged.
    accel_down_mps2: float = 0.0
    valid: bool = True
    sequence: Optional[int] = None
    source_topic: Optional[str] = None
    source_instance: Optional[int] = None


@dataclass(frozen=True)
class GnssSample:
    timestamp_ns: int
    latitude_deg: float
    longitude_deg: float
    position_ne_m: Optional[Vector2] = None    # [north, east], metres
    velocity_ne_mps: Optional[Vector2] = None  # [north, east], m/s
    fix_type: int = 0
    num_sats: int = 0
    hdop: Optional[float] = None
    vdop: Optional[float] = None
    valid: bool = True
    sequence: Optional[int] = None
    source_topic: Optional[str] = None
    source_instance: Optional[int] = None
