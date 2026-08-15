"""Compatibility wrapper for the healthy baseline scenario."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import json

from src.runner import run_experiment


def main():
    exp_dir, _, _, _, metrics = run_experiment("healthy")

    print(f"Saved experiment: {exp_dir}")
    print("Metrics:")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
