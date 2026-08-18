"""
Run a named experiment scenario, or all scenarios at once.

Examples:
    python experiments/run_scenario.py
    python experiments/run_scenario.py --scenario healthy
    python experiments/run_scenario.py --all
    python experiments/run_scenario.py --list
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.runner import list_scenarios, run_all_scenarios, run_experiment, run_experiment_from_ulog


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", default="healthy", help="Named scenario to run.")
    parser.add_argument("--all", action="store_true", help="Run every scenario in AVAILABLE_SCENARIOS.")
    parser.add_argument("--output-root", default="experiments", help="Directory for experiment outputs.")
    parser.add_argument("--list", action="store_true", help="List available scenarios and exit.")
    parser.add_argument(
        "--ulog", default=None,
        help="Replay a real PX4 .ulg log through the estimator instead of a synthetic scenario.",
    )
    parser.add_argument(
        "--reference-topic", default="vehicle_local_position_groundtruth",
        help="Topic to score the estimate against when using --ulog. "
             "Use 'vehicle_local_position' to compare against PX4's own estimate instead of ground truth.",
    )
    args = parser.parse_args()

    if args.ulog:
        exp_dir, _, _, _, metrics = run_experiment_from_ulog(
            args.ulog,
            output_root=args.output_root,
            groundtruth_topic=args.reference_topic,
        )
        print(f"Saved experiment: {exp_dir}")
        print("Metrics:")
        print(json.dumps(metrics, indent=2))
        return

    if args.list:
        for scenario_name in list_scenarios():
            print(scenario_name)
        return

    if args.all:
        results = run_all_scenarios(output_root=args.output_root)
        for name, (exp_dir, _, _, _, metrics) in results.items():
            print(f"[{name}] saved: {exp_dir}")
            print(json.dumps(metrics, indent=2))
        print(f"\nRan {len(results)} scenario(s).")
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
