import sys

import numpy as np
from pyulog import ULog

path = sys.argv[1]
log = ULog(path)

for d in log.data_list:
    if d.name == "vehicle_local_position_groundtruth":
        ts = np.asarray(d.data["timestamp"])
        diffs = np.diff(ts)
        print(f"multi_id={d.multi_id} rows={len(ts)}")
        print(f"first 10 timestamps: {ts[:10]}")
        print(f"first 10 diffs: {diffs[:10]}")
        print(f"unique diff values (first 20): {sorted(set(diffs.tolist()))[:20]}")
        print(f"fraction of zero diffs: {(diffs == 0).mean():.4f}")
        print(f"median diff: {np.median(diffs)}")
        print(f"mean diff (nonzero only): {diffs[diffs != 0].mean() if (diffs != 0).any() else 'n/a'}")
