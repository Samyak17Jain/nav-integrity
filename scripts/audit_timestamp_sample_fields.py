"""Audits real PX4 CSV exports for presence of the timestamp_sample field.

Received from Person H (Week4 completion bundle, 2026-08-26), intended
to close the "timestamp_sample field availability/placement per topic"
pre-RTL item (docs/hardware_decisions_h_week4.md item 9). Compiles and
runs cleanly, but no CSVs were provided to run it against, so that item
remains open until it's actually been run against real data and the
result recorded.
"""

import csv
import glob
import os
import sys

directory = sys.argv[1] if len(sys.argv) > 1 else "."

patterns = [
    "*sensor_combined*.csv",
    "*vehicle_gps_position*.csv",
    "*vehicle_attitude*.csv",
]

print("========== TIMESTAMP FIELD AUDIT ==========")

for pattern in patterns:
    files = glob.glob(os.path.join(directory, pattern))
    if not files:
        print(f"\n{pattern}: NOT FOUND")
        continue

    for path in files:
        with open(path, newline="") as f:
            header = next(csv.reader(f), [])

        print(f"\nFile: {os.path.basename(path)}")
        print(f"Has timestamp: {'timestamp' in header}")
        print(f"Has timestamp_sample: {'timestamp_sample' in header}")

print("\n========== END AUDIT ==========")
