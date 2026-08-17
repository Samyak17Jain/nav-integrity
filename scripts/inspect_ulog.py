"""
Inspect a PX4 ULog file: list every topic, its instance count, row count,
and effective sample rate.

Usage: python inspect_ulog.py /path/to/log.ulg
"""
import sys

from pyulog import ULog


def main():
    path = sys.argv[1]
    log = ULog(path)

    print(f"File: {path}")
    header = f"{'Topic':35s} {'inst':>4s} {'rows':>8s} {'rate(Hz)':>10s}"
    print(header)
    print("-" * len(header))

    for d in sorted(log.data_list, key=lambda d: (d.name, d.multi_id)):
        n = len(d.data["timestamp"])
        if n > 1:
            dur = (d.data["timestamp"][-1] - d.data["timestamp"][0]) / 1e6
        else:
            dur = 0
        rate = n / dur if dur > 0 else 0
        print(f"{d.name:35s} {d.multi_id:4d} {n:8d} {rate:10.2f}")


if __name__ == "__main__":
    main()
