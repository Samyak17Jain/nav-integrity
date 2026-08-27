# Customer Demo Presentation Guide

This guide is for **Person N** (technical lead) to run and structure the navigation-integrity observer demonstration on customer discovery calls.

**Integration note (Person D, 2026-08-27):** merged from `origin/person_n`
after independently rerunning all 7 registered scenarios rather than
trusting the doc's numbers. Three corrections made: (1) the talk-track
script referenced a `HIGH_DYNAMICS_OUT_OF_ENVELOPE` alert that doesn't
exist in the code — removed (see `docs/operating_envelope.md`'s same-day
correction); (2) the claimed "0.20s – 0.82s" detection latency range
excluded `imu_bias_drift_10s`, which actually takes 7.20s (CUSUM
accumulates slow drift gradually by design, so this is expected, not a
bug — but the range needs to say so, not hide it); (3) the positioning
doc link pointed to a local path on N's own machine — fixed to a
relative link. Everything else below (detection rate, false-alarm rate,
the other five latencies) reproduced exactly.

---

## 1. Demo Setup & Command Reference

The demo script runs simulated flights in your local terminal. It replays real-time telemetry, EKF innovations, and monitor state changes.

### Run the Interactive Demo:
```bash
python scripts/customer_demo.py
```
This lists all available registered scenarios (such as `healthy`, `gnss_dropout_5s`, `gnss_jump_5m`, `imu_bias_drift_10s`) and prompts you to select one.

### Quick Command Examples for Live Calls:
*   **GNSS Position Jump (Recommended first demo)**:
    ```bash
    python scripts/customer_demo.py --scenario gnss_jump_5m --speed 1.5
    ```
    *Demonstrates the chi-square EKF innovation spike. The EKF detects the anomaly instantly, triggers an innovation gate reject, and the monitor alerts `UNTRUSTED` within 0.20s.*
*   **GNSS Outage/Dropout**:
    ```bash
    python scripts/customer_demo.py --scenario gnss_dropout_5s --speed 1.5
    ```
    *Demonstrates timing-out behavior. After 1.0s of missing GNSS updates, the watchdog transitions the state to `LOST`.*
*   **Healthy Baseline (To show zero false alarms)**:
    ```bash
    python scripts/customer_demo.py --scenario healthy --speed 2.0 --step-size 15
    ```
    *Shows stable `TRUSTED` state and low EKF tracking residuals throughout.*

### CLI Flags:
*   `--speed <float>`: Telemetry replay speed multiplier (default: `1.0`). Use `1.5` or `2.0` on calls to keep the demo moving quickly.
*   `--step-size <int>`: Telemetry thinning interval (default: `10`). Increase to print fewer rows if the terminal output rolls too fast.

---

## 2. Talk Track & Framing Strategy (DOs and DON'Ts)

Following the [customer_demo_positioning.md](customer_demo_positioning.md) alignment, frame the technology carefully:

*   **DON'T** frame this as "our navigation system that replaces the autopilot EKF." 
    *   *Why?* Customers will ask about the tracking error during violent maneuvers. You want to avoid competing directly with PX4's full 3D EKF2 on pose tracking.
*   **DO** frame this as an **independent, certifiable watchdog layer**:
    *   *Script*: *"We are not building a replacement flight controller EKF. We are building a certifiable, hardware-isolated Integrity Watchdog. Under the hood, we run a lightweight 2D estimator to generate innovation residuals. The watchdog evaluates these residuals to detect and isolate sensor faults."*
*   **DO** frame EKF limitations as safety boundaries, but only claim what's actually implemented today:
    *   *Script*: *"Our current observer is built for standard flight envelopes (under 30° roll/pitch, by design). Today the watchdog degrades on GNSS timing anomalies and large position innovations — both real and demonstrable. Attitude-based out-of-envelope detection is on our near-term roadmap, not yet live, so we don't claim it in a demo."*
    *   Do **not** claim a `HIGH_DYNAMICS_OUT_OF_ENVELOPE` alert exists — it doesn't (see `docs/operating_envelope.md` §5). Reason codes of any kind aren't implemented yet; only the trust-state transition itself (`TRUSTED`/`DEGRADED`/`UNTRUSTED`/`LOST`) is real.

---

## 3. Key Metrics to Highlight in the Summary

At the end of the telemetry run, the script prints an **Observer Report Card**. Highlight these key validation figures to the customer:
1.  **100% Detection Rate**: All 6 registered sensor and timing fault types are detected.
2.  **0.00% False Alarm Rate**: No false alerts are generated during healthy flight.
3.  **Latency**: Abrupt faults (GNSS jump, dropout, stale fix, delay, timing jitter) are flagged within **0.20s – 0.82s**. Slow IMU bias drift takes longer — **7.20s** — because the CUSUM accumulator is designed to catch gradual, sub-threshold drift rather than instant spikes; don't quote the fast range for that scenario on a call.
4.  **Hardware Ready**: The rule-based monitoring engine is O(1) time complexity and matches our FPGA coprocessor design, meaning it can run on an isolated safety circuit without heavy compute overhead.
