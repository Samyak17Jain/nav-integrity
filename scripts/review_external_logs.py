"""
Person N — Week 2 External Log Data Review & Characterization Script

Reviews external PX4 logs (.ulg) for:
1. Data Provenance & Hardware Metadata (System name, HW version, airframe, duration)
2. Topic Schemas, Frames & Units (lat/lon conventions, NED frame conversion, ranges)
3. Timestamp Sanity & Rate Characteristics (IMU rate, Attitude rate, GNSS inter-arrival timing/jitter)
4. 2D Operating Envelope Compatibility (Roll/pitch angles, Z dynamics vs. XY planar motion, Max velocity/accel)

Usage:
  python scripts/review_external_logs.py /path/to/log_directory_or_file [file2.ulg ...]
"""
import glob
import os
import sys

import numpy as np
import pandas as pd
from pyulog import ULog

# Add src to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.px4_adapter import load_attitude_quaternion_df, load_gnss_samples, load_imu_samples
from src.px4_conversion import (
    common_t0_ns,
    convert_gnss_samples,
    convert_imu_samples,
    gnss_measurements_to_df,
    imu_measurements_to_df,
)


def extract_metadata(ulog: ULog) -> dict:
    """Extract hardware, software, and flight metadata from ULog header/initial_parameters."""
    msg_labels = ulog.msg_info_dict
    hardware = msg_labels.get("ver_hw", msg_labels.get("sys_name", "Unknown HW"))
    sw_git = msg_labels.get("ver_sw_release", msg_labels.get("ver_sw", "Unknown SW"))

    # Check for sys_autostart or airframe type
    airframe = "Unknown Airframe"
    for p in ulog.initial_parameters.keys():
        if "SYS_AUTOSTART" in p:
            airframe = f"SYS_AUTOSTART={ulog.initial_parameters[p]}"
            break

    # Calculate overall duration from start to end timestamps across data list
    t_min = float("inf")
    t_max = float("-inf")
    for d in ulog.data_list:
        if len(d.data.get("timestamp", [])) > 0:
            t_min = min(t_min, d.data["timestamp"][0])
            t_max = max(t_max, d.data["timestamp"][-1])
    duration_s = (t_max - t_min) / 1e6 if t_max > t_min else 0.0

    return {
        "hardware": hardware,
        "sw_git": sw_git,
        "airframe": airframe,
        "duration_s": duration_s,
    }


def analyze_attitude_envelope(ulog: ULog) -> dict:
    """Analyze roll/pitch bounds to assess 2D planar motion assumption validity."""
    for d in ulog.data_list:
        if d.name == "vehicle_attitude":
            q0 = d.data.get("q[0]", None)
            q1 = d.data.get("q[1]", None)
            q2 = d.data.get("q[2]", None)
            q3 = d.data.get("q[3]", None)
            if q0 is not None and q1 is not None and q2 is not None and q3 is not None:
                # Convert quaternions to Roll and Pitch angles (degrees)
                # roll = atan2(2*(q0*q1 + q2*q3), 1 - 2*(q1^2 + q2^2))
                # pitch = asin(2*(q0*q2 - q3*q1))
                q0, q1, q2, q3 = np.asarray(q0), np.asarray(q1), np.asarray(q2), np.asarray(q3)
                sinr_cosp = 2 * (q0 * q1 + q2 * q3)
                cosr_cosp = 1 - 2 * (q1**2 + q2**2)
                roll_deg = np.degrees(np.arctan2(sinr_cosp, cosr_cosp))

                sinp = np.clip(2 * (q0 * q2 - q3 * q1), -1.0, 1.0)
                pitch_deg = np.degrees(np.arcsin(sinp))

                max_roll = np.max(np.abs(roll_deg))
                max_pitch = np.max(np.abs(pitch_deg))
                mean_roll = np.mean(np.abs(roll_deg))
                mean_pitch = np.mean(np.abs(pitch_deg))

                # Check 2D violation percentage (|roll| > 15 deg or |pitch| > 15 deg)
                out_of_2d_mask = (np.abs(roll_deg) > 15.0) | (np.abs(pitch_deg) > 15.0)
                pct_out_of_2d = np.mean(out_of_2d_mask) * 100.0

                return {
                    "max_roll_deg": max_roll,
                    "max_pitch_deg": max_pitch,
                    "mean_roll_deg": mean_roll,
                    "mean_pitch_deg": mean_pitch,
                    "pct_out_of_2d": pct_out_of_2d,
                }
    return {
        "max_roll_deg": 0.0,
        "max_pitch_deg": 0.0,
        "mean_roll_deg": 0.0,
        "mean_pitch_deg": 0.0,
        "pct_out_of_2d": 0.0,
    }


def analyze_log(log_path: str) -> dict:
    """Perform comprehensive N-Week-2 audit on a single .ulg file."""
    filename = os.path.basename(log_path)
    ulog = ULog(log_path)
    meta = extract_metadata(ulog)

    # Load streams using src adapter
    imu_samples = load_imu_samples(ulog)
    gnss_samples = load_gnss_samples(ulog)
    attitude_df = load_attitude_quaternion_df(ulog)

    t0_ns = common_t0_ns(imu_samples, gnss_samples)
    imu_meas = convert_imu_samples(imu_samples, t0_ns=t0_ns, attitude_df=attitude_df)
    gnss_meas = convert_gnss_samples(gnss_samples, t0_ns=t0_ns)

    imu_df = imu_measurements_to_df(imu_meas)
    gnss_df = gnss_measurements_to_df(gnss_meas)

    # 1. Topic Schema & Units check
    gnss_schema = "legacy_lat_lon"
    for d in ulog.data_list:
        if d.name in ("vehicle_gps_position", "sensor_gps"):
            if "latitude_deg" in d.data:
                gnss_schema = "modern_deg"
                break

    # 2. Timing Analysis
    imu_dt = np.diff(imu_df["t"].values) if len(imu_df) > 1 else np.array([0.0])
    imu_rate_hz = 1.0 / np.median(imu_dt) if len(imu_dt) > 0 and np.median(imu_dt) > 0 else 0.0
    imu_jitter_ms = np.std(imu_dt) * 1000.0 if len(imu_dt) > 0 else 0.0

    gnss_dt = np.diff(gnss_df["t"].values) if len(gnss_df) > 1 else np.array([0.0])
    gnss_rate_hz = 1.0 / np.median(gnss_dt) if len(gnss_dt) > 0 and np.median(gnss_dt) > 0 else 0.0
    gnss_jitter_ms = np.std(gnss_dt) * 1000.0 if len(gnss_dt) > 0 else 0.0
    gnss_max_gap_s = np.max(gnss_dt) if len(gnss_dt) > 0 else 0.0

    att_dt = np.diff(attitude_df["timestamp_ns"].values * 1e-9) if len(attitude_df) > 1 else np.array([0.0])
    att_rate_hz = 1.0 / np.median(att_dt) if len(att_dt) > 0 and np.median(att_dt) > 0 else 0.0

    # Check GNSS spatial displacement (2D vs 3D altitude if available)
    gnss_x_span = np.max(gnss_df["x"]) - np.min(gnss_df["x"]) if len(gnss_df) > 0 else 0.0
    gnss_y_span = np.max(gnss_df["y"]) - np.min(gnss_df["y"]) if len(gnss_df) > 0 else 0.0
    total_xy_span = np.sqrt(gnss_x_span**2 + gnss_y_span**2)

    # 3. Attitude & 2D Envelope
    att_env = analyze_attitude_envelope(ulog)

    # 4. Scope Assessment
    # High roll/pitch > 25 deg or huge gaps > 2.0s indicate non-ideal 2D scope or severe anomaly
    is_in_2d_scope = (att_env["max_roll_deg"] < 35.0) and (att_env["max_pitch_deg"] < 35.0)
    data_integrity_pass = (imu_rate_hz > 30.0) and (len(gnss_df) > 10) and (len(imu_df) > 100)

    return {
        "filename": filename,
        "hardware": meta["hardware"],
        "duration_s": meta["duration_s"],
        "gnss_schema": gnss_schema,
        "imu_count": len(imu_df),
        "imu_rate_hz": imu_rate_hz,
        "imu_jitter_ms": imu_jitter_ms,
        "att_rate_hz": att_rate_hz,
        "gnss_count": len(gnss_df),
        "gnss_rate_hz": gnss_rate_hz,
        "gnss_jitter_ms": gnss_jitter_ms,
        "gnss_max_gap_s": gnss_max_gap_s,
        "xy_span_m": total_xy_span,
        "max_roll_deg": att_env["max_roll_deg"],
        "max_pitch_deg": att_env["max_pitch_deg"],
        "pct_out_of_2d": att_env["pct_out_of_2d"],
        "is_in_2d_scope": is_in_2d_scope,
        "data_integrity_pass": data_integrity_pass,
    }


def main():
    # The report table uses an emoji marker (see below). The default
    # Windows console codepage (cp1252) can't encode it and raises
    # UnicodeEncodeError mid-run; force UTF-8 stdout/stderr so this
    # doesn't crash on a Windows machine (same fix as scripts/customer_demo.py).
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8")
            except (ValueError, OSError):
                pass

    if len(sys.argv) < 2:
        print("Usage: python scripts/review_external_logs.py /path/to/logs_dir_or_file [...]")
        sys.exit(1)

    targets = sys.argv[1:]
    log_files = []

    for target in targets:
        if os.path.isdir(target):
            log_files.extend(glob.glob(os.path.join(target, "*.ulg")))
        elif os.path.isfile(target) and target.endswith(".ulg"):
            log_files.append(target)

    log_files.sort()
    if not log_files:
        print("No .ulg log files found in provided targets.")
        sys.exit(1)

    print(f"Found {len(log_files)} logs for Person N Week 2 review.\n")
    results = []

    for path in log_files:
        print(f"Analyzing {os.path.basename(path)}...")
        res = analyze_log(path)
        results.append(res)

    df_res = pd.DataFrame(results)

    # Output detailed report
    print("\n" + "=" * 80)
    print("PERSON N — WEEK 2 EXTERNAL LOG DATA CHARACTERIZATION & REVIEW")
    print("=" * 80 + "\n")

    for _, r in df_res.iterrows():
        print(f"📄 File: {r['filename']}")
        print(f"   • Hardware/Build: {r['hardware']}")
        print(f"   • Duration: {r['duration_s']:.1f} s")
        print(f"   • GNSS Schema: {r['gnss_schema']}")
        print(f"   • Sample Counts: IMU={r['imu_count']}, Att={r['att_rate_hz']:.1f}Hz, GNSS={r['gnss_count']}")
        print(f"   • IMU Stream: {r['imu_rate_hz']:.1f} Hz (Jitter: {r['imu_jitter_ms']:.2f} ms)")
        print(f"   • GNSS Stream: {r['gnss_rate_hz']:.2f} Hz (Jitter: {r['gnss_jitter_ms']:.2f} ms, Max Gap: {r['gnss_max_gap_s']:.2f} s)")
        print(f"   • Trajectory 2D Span: {r['xy_span_m']:.1f} m")
        print(f"   • Attitude Bounds: Max Roll={r['max_roll_deg']:.1f}°, Max Pitch={r['max_pitch_deg']:.1f}° ({r['pct_out_of_2d']:.1f}% time > 15°)")
        print(f"   • Integrity Check: {'PASS' if r['data_integrity_pass'] else 'FAIL'}")
        print(f"   • 2D Estimator Scope: {'IN-SCOPE' if r['is_in_2d_scope'] else 'OUT-OF-SCOPE / EXTREME MOTION'}\n")

    # Save CSV summary report
    out_csv = os.path.join("reports", "person_n_week2_log_review.csv")
    os.makedirs("reports", exist_ok=True)
    df_res.to_csv(out_csv, index=False)
    print(f"Saved Person N Week 2 review table to {out_csv}")


if __name__ == "__main__":
    main()
