# Customer Demo Presentation Guide

This guide is for **Person N** (technical lead) to run and structure the navigation-integrity observer demonstration on customer discovery calls.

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

Following the [customer_demo_positioning.md](file:///Users/vinayakagarwal/Desktop/vinayak/work%20personal%20/my%20repo/person_n%20branch/nav-integrity/docs/customer_demo_positioning.md) alignment, frame the technology carefully:

*   **DON'T** frame this as "our navigation system that replaces the autopilot EKF." 
    *   *Why?* Customers will ask about the tracking error during violent maneuvers. You want to avoid competing directly with PX4's full 3D EKF2 on pose tracking.
*   **DO** frame this as an **independent, certifiable watchdog layer**:
    *   *Script*: *"We are not building a replacement flight controller EKF. We are building a certifiable, hardware-isolated Integrity Watchdog. Under the hood, we run a lightweight 2D estimator to generate innovation residuals. The watchdog evaluates these residuals to detect and isolate sensor faults."*
*   **DO** frame EKF limitations as safety boundaries:
    *   *Script*: *"Our current observer is built for standard flight envelopes (under 30° roll/pitch). When a drone pulls an extreme maneuver or goes out of envelope, the watchdog raises an alert (`HIGH_DYNAMICS_OUT_OF_ENVELOPE`). This is the correct, safe behavior—the watchdog signals that sensor fusion has degraded rather than failing silently."*

---

## 3. Key Metrics to Highlight in the Summary

At the end of the telemetry run, the script prints an **Observer Report Card**. Highlight these key validation figures to the customer:
1.  **100% Detection Rate**: All 6 registered sensor and timing fault types are detected.
2.  **0.00% False Alarm Rate**: No false alerts are generated during healthy flight.
3.  **Low Latency**: Anomalies are flagged within **0.20s – 0.82s**.
4.  **Hardware Ready**: The rule-based monitoring engine is O(1) time complexity and matches our FPGA coprocessor design, meaning it can run on an isolated safety circuit without heavy compute overhead.
