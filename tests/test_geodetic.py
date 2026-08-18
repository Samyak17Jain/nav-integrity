import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.geodetic import lla_to_local_ne


def test_same_point_as_reference_gives_zero_zero():
    north, east = lla_to_local_ne(47.397, 8.546, 47.397, 8.546)

    assert north == 0.0
    assert east == 0.0


def test_one_degree_latitude_north_is_roughly_111km():
    # 1 degree of latitude is ~111.19 km everywhere on Earth (equirectangular approx)
    north, east = lla_to_local_ne(48.397, 8.546, 47.397, 8.546)

    assert 110_000 < north < 112_000
    assert abs(east) < 1.0  # same longitude -> no east displacement


def test_east_displacement_scales_with_cos_latitude():
    # At higher latitude, a given longitude delta covers less ground distance
    ref_lat = 47.397
    _, east_at_47 = lla_to_local_ne(ref_lat, 9.546, ref_lat, 8.546)

    ref_lat_high = 70.0
    _, east_at_70 = lla_to_local_ne(ref_lat_high, 9.546, ref_lat_high, 8.546)

    assert abs(east_at_70) < abs(east_at_47)


def test_small_displacement_is_symmetric():
    ref_lat, ref_lon = 47.397, 8.546
    north_pos, east_pos = lla_to_local_ne(ref_lat + 0.001, ref_lon, ref_lat, ref_lon)
    north_neg, east_neg = lla_to_local_ne(ref_lat - 0.001, ref_lon, ref_lat, ref_lon)

    assert math.isclose(north_pos, -north_neg, rel_tol=1e-9)
    assert east_pos == east_neg == 0.0
