"""Audits real PX4 CSV exports for presence of the timestamp_sample field.

Received from Person H (Week4 completion bundle, 2026-08-26), intended
to close the "timestamp_sample field availability/placement per topic"
pre-RTL item (docs/hardware_decisions_h_week4.md item 9).

Update (2026-08-26): the run this was meant to enable has now happened
- results recorded in docs/timestamp_sample_audit.md. That item is
closed. The script itself still hasn't been executed inside this repo/
environment specifically (the recorded run used H's own environment),
but the result is corroborated by field presence being a PX4
topic-schema property, not flight-specific behavior.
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
