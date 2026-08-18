"""
Geodetic conversion: latitude/longitude -> local North/East metres.

Uses an equirectangular (flat-Earth) approximation around a reference
origin. This is NOT a full WGS84 geodesic calculation - accurate to
within a few metres over local-scale distances (a few km), which is
adequate for this project's current 2D scope, but should not be treated
as survey-grade.

Per docs/coordinate_frames.md §9: the reference origin must be recorded
explicitly and must not change silently during one run.
"""

from __future__ import annotations

import math

# WGS84 mean Earth radius, metres. Adequate for the equirectangular
# approximation; not using the full WGS84 ellipsoid model.
_EARTH_RADIUS_M = 6_371_000.0


def lla_to_local_ne(
    latitude_deg: float,
    longitude_deg: float,
    reference_latitude_deg: float,
    reference_longitude_deg: float,
) -> tuple[float, float]:
    """Convert a lat/lon pair to local (north_m, east_m) relative to a
    reference origin, using an equirectangular approximation.

    north_m = R * (lat - ref_lat)
    east_m  = R * (lon - ref_lon) * cos(ref_lat)

    Both accurate to within a few metres for displacements up to a few
    km from the reference point - fine for this project's scope, not
    for long-range or high-precision navigation.
    """
    lat_rad = math.radians(latitude_deg)
    ref_lat_rad = math.radians(reference_latitude_deg)
    lon_rad = math.radians(longitude_deg)
    ref_lon_rad = math.radians(reference_longitude_deg)

    north_m = _EARTH_RADIUS_M * (lat_rad - ref_lat_rad)
    east_m = _EARTH_RADIUS_M * (lon_rad - ref_lon_rad) * math.cos(ref_lat_rad)

    return (north_m, east_m)
