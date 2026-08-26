"""Independently validate IMU/GNSS timing thresholds against a raw PX4 ULog.

Runs the v0 timestamp/stream-health monitor's gap/duplicate/out-of-order/
stale checks (docs/timestamp_stream_health_monitor_spec.md) directly
against sensor_combined and vehicle_gps_position in a .ulg file via
pyulog, independent of any pre-converted CSVs or reported numbers.

Usage:
    python scripts/validate_ulog_thresholds.py <path-to.ulg>
"""

from __future__ import annotations

import sys

import numpy as np
import pyulog

IMU_GAP_US = 8_000
GNSS_GAP_US = 64_000
GNSS_STALE_US = 96_000


def _topic(ulog: pyulog.ULog, name: str, instance: int = 0):
    for d in ulog.data_list:
        if d.name == name and d.multi_id == instance:
            return d.data
    raise ValueError(f"topic {name!r} (instance {instance}) not found in log")


def analyze(name: str, ts: np.ndarray, gap_threshold_us: int) -> dict:
    dt = np.diff(ts)
    duplicates = int(np.sum(dt == 0))
    out_of_order = int(np.sum(dt < 0))
    gap_mask = dt > gap_threshold_us
    gaps = [(int(ts[i]), int(ts[i + 1]), int(dt[i])) for i in np.where(gap_mask)[0]]

    print(f"=== {name} ===")
    print(f"samples: {len(ts)}, duration_s: {(ts[-1] - ts[0]) / 1e6:.2f}")
    print(f"median interval us: {float(np.median(dt))}")
    print(f"duplicates (dt==0): {duplicates}")
    print(f"out-of-order (dt<0): {out_of_order}")
    print(f"gaps > {gap_threshold_us}us: {len(gaps)}")
    for a, b, d in gaps:
        print(f"  {a} -> {b} : {d}us")
    print()

    return {
        "samples": len(ts),
        "duplicates": duplicates,
        "out_of_order": out_of_order,
        "gaps": gaps,
    }


def main(path: str) -> None:
    ulog = pyulog.ULog(path)

    imu_ts = np.asarray(_topic(ulog, "sensor_combined")["timestamp"], dtype=np.int64)
    gnss_ts = np.asarray(_topic(ulog, "vehicle_gps_position")["timestamp"], dtype=np.int64)

    analyze("IMU / sensor_combined", imu_ts, IMU_GAP_US)
    analyze("GNSS / vehicle_gps_position", gnss_ts, GNSS_GAP_US)

    # GNSS staleness in the real spec is "now - last_accepted_gnss_timestamp"
    # evaluated continuously by a live monitor. Offline, the closest available
    # proxy is elapsed time between consecutive accepted GNSS samples - it
    # will under-count relative to a live monitor if the log ends mid-gap,
    # but is exact for any gap that closes before the log ends.
    gnss_dt = np.diff(gnss_ts)
    stale_mask = gnss_dt > GNSS_STALE_US
    print(f"GNSS stale (>{GNSS_STALE_US}us between consecutive GNSS samples): {int(np.sum(stale_mask))}")
    for i in np.where(stale_mask)[0]:
        print(f"  {int(gnss_ts[i])} -> {int(gnss_ts[i + 1])} : {int(gnss_dt[i])}us")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python scripts/validate_ulog_thresholds.py <path-to.ulg>")
    main(sys.argv[1])
