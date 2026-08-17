"""
Smoke test against a real PX4 SITL log. Skipped automatically if pyulog
isn't installed or no real log is available locally - this test is not
meant to run in CI (real .ulg files aren't committed to the repo, see
docs/reports_policy.md), only as a local sanity check when you have a
real log on disk.

Set NAV_INTEGRITY_TEST_ULOG to a real .ulg path to enable this test:
    NAV_INTEGRITY_TEST_ULOG=/path/to/log.ulg pytest tests/test_px4_adapter_live.py
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

pyulog = pytest.importorskip("pyulog")

LIVE_LOG_PATH = os.environ.get("NAV_INTEGRITY_TEST_ULOG")

pytestmark = pytest.mark.skipif(
    not LIVE_LOG_PATH or not os.path.isfile(LIVE_LOG_PATH),
    reason="Set NAV_INTEGRITY_TEST_ULOG to a real .ulg file to run this test",
)


def test_real_log_produces_nonempty_imu_and_gnss_samples():
    from src.px4_adapter import load_gnss_samples, load_imu_samples

    ulog = pyulog.ULog(LIVE_LOG_PATH)

    imu_samples = load_imu_samples(ulog)
    gnss_samples = load_gnss_samples(ulog)

    assert len(imu_samples) > 0, "expected sensor_combined data in a real SITL log"
    assert len(gnss_samples) > 0, "expected vehicle_gps_position data in a real SITL log"

    # timestamps should be monotonically non-decreasing within each stream
    imu_ts = [s.timestamp_ns for s in imu_samples]
    assert imu_ts == sorted(imu_ts)

    gnss_ts = [s.timestamp_ns for s in gnss_samples]
    assert gnss_ts == sorted(gnss_ts)

    # sanity: accel z-ish magnitude should be near gravity for a real IMU at rest/hover
    first_accel = imu_samples[0].accel_body_mps2
    assert abs(first_accel[0]) < 20  # loose physical bound, not a precise check
