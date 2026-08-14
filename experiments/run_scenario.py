"""
Run a named experiment scenario.

Examples:
    python experiments/run_scenario.py
    python experiments/run_scenario.py --scenario healthy
    python experiments/run_scenario.py --list
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.runner import list_scenarios, run_experiment


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", default="healthy", help="Named scenario to run.")
    parser.add_argument("--output-root", default="experiments", help="Directory for experiment outputs.")
    parser.add_argument("--list", action="store_true", help="List available scenarios and exit.")
    args = parser.parse_args()

    if args.list:
        for scenario_name in list_scenarios():
            print(scenario_name)
        return

    exp_dir, _, _, _, metrics = run_experiment(
        scenario_name=args.scenario,
        output_root=args.output_root,
    )

    print(f"Saved experiment: {exp_dir}")
    print("Metrics:")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
