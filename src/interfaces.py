"""
Internal PX4-facing sensor interfaces (Week 1 draft).

Defines the frozen dataclasses described in docs/internal_interfaces.md -
the target schema for Week 3's PX4/ULog adapter.

NOT YET WIRED IN: these are separate from and do not replace
src/data_io.py's ImuMeasurement/GnssMeasurement, which are the simpler
schema the synthetic simulator/EKF/runner pipeline currently uses.
When the Week 3 PX4 adapter is built, expect either:
  (a) data_io.py's schema grows to match this one, or
  (b) this module's samples get converted into data_io.py's schema
      at the adapter boundary.
Don't assume the two are interchangeable until that decision is made.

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
