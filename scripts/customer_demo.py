#!/usr/bin/env python3
"""
Interactive customer-facing technical demonstration script.
Simulates a real-time flight replay, visualizing EKF innovations,
state transitions, and integrity alerts in the terminal.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
import json
import math
import numpy as np
import pandas as pd

# Align python path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# The telemetry table uses block-drawing characters (█░◀). The default
# Windows console codepage (cp1252) can't encode them and raises
# UnicodeEncodeError mid-demo; force UTF-8 stdout/stderr so the script
# doesn't crash on a customer's machine.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8")
        except (ValueError, OSError):
            pass

from src.runner import list_scenarios, get_scenario, run_experiment

# ANSI Colors for terminal visualization
RESET = "\033[0m"
BOLD = "\033[1m"
UNDERLINE = "\033[4m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
RED = "\033[31m"
CYAN = "\033[36m"
MAGENTA = "\033[35m"

# State to color mapping
STATE_COLORS = {
    "TRUSTED": GREEN,
    "DEGRADED": YELLOW,
    "UNTRUSTED": RED,
    "LOST": RED
}


def print_banner(text: str, color: str = BOLD) -> None:
    print(f"\n{color}{'=' * 80}{RESET}")
    print(f"{color}{text:^80}{RESET}")
    print( color + "=" * 80 + RESET)


def get_ascii_bar(val: float, max_val: float = 10.0, width: int = 15) -> str:
    """Returns a simple ASCII bar representing a magnitude."""
    if math.isnan(val):
        return "N/A".center(width)
    filled = min(width, int((val / max_val) * width))
    bar = "█" * filled + "░" * (width - filled)
    return bar


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the interactive customer demo.")
    parser.add_argument("--scenario", default=None, help="Scenario to run (fallback to interactive menu).")
    parser.add_argument("--speed", type=float, default=1.0, help="Playback speed multiplier (e.g. 2.0 for 2x fast-forward).")
    parser.add_argument("--step-size", type=int, default=10, help="Print every N-th step to speed up playback.")
    args = parser.parse_args()

    scenarios = list_scenarios()

    if args.scenario is None:
        print_banner("NAV-INTEGRITY OBSERVER DEMO: REGISTRY SELECTOR", CYAN)
        print(f"\n{BOLD}Available Scenarios:{RESET}")
        for idx, s_name in enumerate(scenarios, 1):
            s = get_scenario(s_name)
            desc = s.description
            print(f"  [{idx}] {BOLD}{s_name:<25}{RESET} — {desc}")
        
        while True:
            try:
                choice = input(f"\n{BOLD}Select a scenario index [1-{len(scenarios)}]: {RESET}").strip()
                if not choice:
                    selected_name = "healthy"
                    break
                idx = int(choice)
                if 1 <= idx <= len(scenarios):
                    selected_name = scenarios[idx - 1]
                    break
                print(f"{RED}Invalid index. Please select between 1 and {len(scenarios)}.{RESET}")
            except ValueError:
                print(f"{RED}Please enter a valid integer index.{RESET}")
    else:
        if args.scenario not in scenarios:
            print(f"{RED}Error: Scenario '{args.scenario}' not found. Choices: {', '.join(scenarios)}{RESET}")
            sys.exit(1)
        selected_name = args.scenario

    s_meta = get_scenario(selected_name)
    
    print_banner(f"REPLAYING EXPERIMENT: {selected_name.upper()}", CYAN)
    print(f"{BOLD}Description:{RESET} {s_meta.description}")
    print(f"{BOLD}Fault Injected:{RESET} {s_meta.metadata.get('fault', {}).get('type', 'none')}")
    if s_meta.metadata.get('fault', {}).get('onset_time_s') is not None:
        print(f"  - Onset Time: {s_meta.metadata['fault']['onset_time_s']} s")
        print(f"  - Duration:   {s_meta.metadata['fault']['duration_s']} s")
    
    print(f"\n{YELLOW}Running EKF & Integrity Monitor simulation...{RESET}")
    
    # Run the actual pipeline to generate the results
    exp_dir, raw_df, gnss_df, estimate_df, metrics = run_experiment(
        scenario_name=selected_name,
        output_root="experiments",
    )
    
    print(f"{GREEN}Simulation completed successfully. Results saved in: {exp_dir}{RESET}")
    print(f"\nPress ENTER to start the real-time flight telemetry replay (Speed: {args.speed}x)...")
    input()
    
    # Align true and estimate DataFrames by t to compute real-time error
    merged_df = pd.merge(
        raw_df[["t", "true_x", "true_y"]],
        estimate_df[["t", "est_x", "est_y", "innovation_norm", "state", "reason"]],
        on="t",
        how="inner"
    ).sort_values("t")
    
    print_banner("WATCHDOG TELEMETRY STREAM", BOLD)
    
    # Visual Table Header
    print(f"{BOLD}{'Time (s)':^10} | {'Pos (N, E) m':^18} | {'Est Error (m)':^14} | {'NIS Innovation':^15} | {'Trust State':^13} | {'Alert/Reason'}{RESET}")
    print("-" * 100)
    
    last_state = "TRUSTED"
    onset_time = s_meta.metadata.get('fault', {}).get('onset_time_s')
    
    # Iteration loop mimicking streaming telemetry
    rows = list(merged_df.itertuples())
    for index, row in enumerate(rows):
        # Sample steps for speedup
        if index % args.step_size != 0 and index != len(rows) - 1:
            continue
            
        t = row.t
        true_x, true_y = row.true_x, row.true_y
        est_x, est_y = row.est_x, row.est_y
        nis = row.innovation_norm
        state = row.state
        reason = row.reason
        
        # Calculate distance error
        error = math.sqrt((est_x - true_x)**2 + (est_y - true_y)**2)
        
        state_color = STATE_COLORS.get(state, BOLD)
        state_str = f"{state_color}{BOLD}{state:<9}{RESET}"
        
        # Format NIS
        nis_str = f"{nis:7.2f}" if not math.isnan(nis) else "    N/A"
        nis_color = RED if (not math.isnan(nis) and nis >= 30.0) else (YELLOW if (not math.isnan(nis) and nis >= 15.0) else RESET)
        nis_display = f"{nis_color}{nis_str}{RESET} {get_ascii_bar(nis, max_val=40.0, width=8)}"
        
        # Detect state change alerts
        alert_str = ""
        if state != last_state:
            alert_str = f"{state_color}{BOLD}◀◀ State changed to {state} ({reason or 'Triggered'}){RESET}"
            last_state = state
            
        # Check if fault was just injected at this timestamp
        if onset_time is not None and abs(t - onset_time) < 0.1:
            alert_str += f" {MAGENTA}{BOLD}◀◀ [FAULT INJECTED]{RESET}"
            
        # Format positions
        pos_str = f"({est_x:5.1f}, {est_y:5.1f})"
        
        # Output telemetry row
        print(f"{t:8.2f} s | {pos_str:<18} | {error:10.2f} m | {nis_display} | {state_str} | {alert_str}")
        
        # Emulate timing delay relative to speed
        if index < len(rows) - 1:
            # dt between steps
            next_t = rows[index + args.step_size if index + args.step_size < len(rows) else -1].t
            sleep_s = (next_t - t) / args.speed
            time.sleep(min(sleep_s, 0.2))  # cap sleep to 200ms to keep demo snappy
            
    print("-" * 100)

    # Final Summary Dashboard
    print_banner("INTEGRITY OBSERVER REPORT CARD (v0)", CYAN)

    # Frame EKF correctly (Innovation generator, not primary estimator)
    print(f"{BOLD}Independent Observer Positioning:{RESET}")
    print(f"  - The 2D EKF acts strictly as a {BOLD}residual generator{RESET} for watchdog metrics.")
    print("  - It is an out-of-band observer, not a replacement for PX4's 3D EKF2.")
    print("  - All state transitions and safety warnings are certifiable & deterministic.")

    # Detection/false-alarm outcome is derived directly from the full-resolution
    # merged_df state column (not `metrics`, which comes from compute_error_metrics()
    # and never carries detected/detection_time_s/false_alarm/duration_s — reading
    # those via .get(..., False/0.0) silently reported every fault as "missed").
    duration_s = float(merged_df["t"].iloc[-1] - merged_df["t"].iloc[0]) if not merged_df.empty else 0.0
    non_trusted = merged_df[merged_df["state"] != "TRUSTED"]

    print(f"\n{BOLD}Observer Performance Metrics:{RESET}")
    print(f"  - Total Replay Duration:       {duration_s:.2f} s")
    print(f"  - Max Tracking Error:          {metrics.get('max_pos_error_m', 0.0):.2f} m")

    # Fault metrics
    fault_type = s_meta.metadata.get('fault', {}).get('type', 'none')
    if fault_type != 'none':
        after_onset = non_trusted[non_trusted["t"] >= onset_time] if onset_time is not None else non_trusted
        detected = not after_onset.empty
        detection_time_s = float(after_onset["t"].iloc[0] - onset_time) if detected and onset_time is not None else 0.0
        status_str = f"{GREEN}PASSED (Detected){RESET}" if detected else f"{RED}FAILED (Missed){RESET}"
        print(f"  - Fault Type:                  {BOLD}{fault_type}{RESET}")
        print(f"  - Verification Outcome:        {status_str}")
        print(f"  - Detection Latency:           {BOLD}{detection_time_s:.2f} s{RESET}")
    else:
        false_alarm = not non_trusted.empty
        status_str = f"{GREEN}PASSED (No False Alarms){RESET}" if not false_alarm else f"{RED}FAILED (False Alarm Raised){RESET}"
        print(f"  - Fault Type:                  {BOLD}None (Healthy Baseline){RESET}")
        print(f"  - Verification Outcome:        {status_str}")

    print(f"  - Position RMSE:               {metrics.get('rmse_pos_m', 0.0):.4f} m")
    print(f"  - Velocity RMSE:               {metrics.get('rmse_vel_mps', 0.0):.4f} m/s")
    print("=" * 80)


if __name__ == "__main__":
    main()
