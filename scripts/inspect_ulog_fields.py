"""
Show field names and a few sample rows for specific topics in a ULog file.

Usage: python inspect_ulog_fields.py /path/to/log.ulg topic1 topic2 ...
"""
import sys

from pyulog import ULog


def main():
    path = sys.argv[1]
    topic_names = sys.argv[2:]
    log = ULog(path)

    for d in log.data_list:
        if d.name not in topic_names:
            continue
        print(f"\n=== {d.name} (instance {d.multi_id}) ===")
        print(f"Fields: {list(d.data.keys())}")
        n = len(d.data['timestamp'])
        print(f"Row count: {n}")
        print("First row:")
        for k, v in d.data.items():
            print(f"  {k}: {v[0]}")
        print("Second row (to see timestamp delta / units):")
        if n > 1:
            for k, v in d.data.items():
                print(f"  {k}: {v[1]}")


if __name__ == "__main__":
    main()
