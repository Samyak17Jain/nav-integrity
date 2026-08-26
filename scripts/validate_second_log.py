"""IMU/GNSS gap-threshold validator against a real PX4 CSV export.

Received from Person H (Week4 completion bundle, 2026-08-26) as the tool
behind the "second independent log" validation claimed in
docs/hardware_decision_signoff.md. Compiles and runs cleanly, but no
input CSVs were provided alongside it, so the specific numbers claimed
(IMU 27,010 samples / GNSS 3,276 samples / 1 IMU gap / 0 GNSS gaps)
have not been independently reproduced here. Those sample counts are
also an exact match for docs/week3_report_A.md's run_01.ulg replay
(27,010 IMU @ 250Hz, 3,276 GNSS @ 30Hz), which raised a concern this
was run_01.ulg re-run under a different label rather than a genuinely
second log.

Resolved 2026-08-26: H directly confirmed this is a separate,
independent flight (~4 minutes, distinct from run_01.ulg's ~108s).
The sample-count match itself is not independently re-derived here (no
raw ULog/CSV for either log in this repo), but the underlying concern
is addressed by H's direct confirmation.
"""

import csv
import sys

IMU_GAP_US = 8000
GNSS_GAP_US = 64000

def read_timestamps(path):
    timestamps = []
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        if "timestamp" not in reader.fieldnames:
            raise ValueError(f"{path}: no 'timestamp' column")
        for row in reader:
            if row["timestamp"] not in ("", None):
                timestamps.append(float(row["timestamp"]))
    return timestamps

def analyze(name, timestamps, threshold):
    gaps = []
    for a, b in zip(timestamps, timestamps[1:]):
        dt = b - a
        if dt > threshold:
            gaps.append((a, b, dt))
    intervals = [b-a for a,b in zip(timestamps,timestamps[1:]) if b >= a]
    intervals.sort()
    median = intervals[len(intervals)//2] if intervals else 0
    print(f"\n{name}\n{'-'*50}")
    print(f"Samples          : {len(timestamps)}")
    print(f"First timestamp  : {timestamps[0]}")
    print(f"Last timestamp   : {timestamps[-1]}")
    print(f"Median interval  : {median:.0f} us")
    print(f"Threshold        : {threshold} us")
    print(f"Gaps detected    : {len(gaps)}")
    for a,b,dt in gaps[:10]:
        print(f"  {a:.0f} -> {b:.0f} : {dt:.0f} us")
    return gaps

if len(sys.argv) != 3:
    print("Usage: python3 scripts/validate_second_log.py <sensor_combined.csv> <vehicle_gps_position.csv>")
    sys.exit(1)

imu = read_timestamps(sys.argv[1])
gnss = read_timestamps(sys.argv[2])

print("========== SECOND REAL LOG VALIDATION ==========")
imu_gaps = analyze("IMU / sensor_combined", imu, IMU_GAP_US)
gnss_gaps = analyze("GNSS / vehicle_gps_position", gnss, GNSS_GAP_US)

print("\n========== RESULT ==========")
print(f"IMU gaps > 8 ms       : {len(imu_gaps)}")
print(f"GNSS gaps > 64 ms     : {len(gnss_gaps)}")
print("\nThresholds under test:")
print("  IMU gap              : 8000 us")
print("  GNSS gap             : 64000 us")
print("  GNSS stale           : 96000 us")
print("\nNOTE: This script validates gap behavior only.")
print("GNSS stale requires elapsed-time monitoring.")
