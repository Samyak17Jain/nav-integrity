# Operational Flight Envelope Specification (v0 Frozen)

**Integration note (Person D, 2026-08-27):** merged from `origin/person_n`
after independently checking every claim against `src/integrity_monitor.py`
and `src/ekf.py`, the same standard applied to every teammate submission
this sprint. Section 4's GNSS-timing numbers (8ms jitter, 350ms latency,
1.0s timeout) are real — they match `TIMING_JITTER_THRESHOLD_S`,
`TIMING_DELAY_THRESHOLD_S`, and `GNSS_TIMEOUT_S` in
`src/integrity_monitor.py` exactly. Sections 1–3's attitude/rate/velocity
limits are **not measured or enforced anywhere in the code** — there is no
roll/pitch/angular-rate/velocity/acceleration check in the monitor at
all — so they've been relabeled below as analytically-derived recommended
bounds (the physical reasoning is sound) rather than implemented limits.
Section 5 originally claimed the monitor emits a `HIGH_DYNAMICS_OUT_OF_ENVELOPE`
reason code; that code does not exist anywhere in the codebase, and no
reason code of any kind is currently emitted — `reason` is a hardcoded
empty-string placeholder end to end (see the same-day correction to
`docs/estimator_input_output.md`). Rewritten to state what's actually
implemented versus proposed.

This document defines the exact operational flight envelope of the 2D linear Extended Kalman Filter navigation integrity observer. 

Because the observer utilizes a 2D linear state representation, it is mathematically bounded by assumptions of horizontal, planar flight. Operating the vehicle outside this envelope will result in tracking divergence or false alerts if not handled explicitly.

---

## 1. Attitude Limits (Roll & Pitch) — analytical bound, not enforced by code

*   **Maximum Roll Angle ($\phi$)**: $\pm 30.0^\circ$ (absolute value)
*   **Maximum Pitch Angle ($\theta$)**: $\pm 30.0^\circ$ (absolute value)

### Rationale:
Our 2D EKF is designed for horizontal position and velocity estimation. While the ingestion layer now rotates body-frame accelerations to the NED world frame using the full quaternion, the EKF does not model the vertical axis (Down/$z$). 

During banked turns or nose-up/down maneuvers, a portion of the gravity vector projects onto the body forward/right axes. Under high pitch/roll ($>30.0^\circ$), this gravity projection introduces significant vertical accelerations that are not modeled by the 2D filter, leading to large position innovation residuals. Pitch angles approaching the gimbal-lock boundary ($\pm 90.0^\circ$) also make attitude mapping ill-conditioned.

---

## 2. Rotational Dynamics (Angular Rates) — analytical bound, not enforced by code

*   **Maximum Angular Rate (Roll, Pitch, Yaw)**: $100.0^\circ/\text{s}$

### Rationale:
High-speed rotations exacerbate small time-matching offsets between the independent IMU and GNSS sensor streams. Even with SLERP attitude interpolation, angular rates exceeding $100.0^\circ/\text{s}$ can cause transient rotation alignment errors. 

Furthermore, real PX4 logs exhibit duplicate-timestamp artifacts on the `vehicle_attitude` topic during extreme rotations ($>5000^\circ/\text{s}$ observed in SITL stress tests), which corrupts the geodesic angular rate calculation.

---

## 3. Linear Dynamics (Velocity & Acceleration) — analytical bound, not enforced by code

*   **Maximum Horizontal Velocity ($v_x, v_y$)**: $15.0\text{ m/s}$
*   **Maximum Horizontal Acceleration ($a_x, a_y$)**: $15.0\text{ m/s}^2$ (~$1.5\text{g}$)

### Rationale:
Linear velocity limits are designed to prevent large EKF initialization transients during startup. The filter starts with $v_0 = [0, 0]^T$ and converges via GNSS correction updates over the first 2–10 seconds of flight. High initial velocities exceed the covariance bounds, leading to transient innovation spikes.

---

## 4. Sensor & Timing Specifications — implemented and verified

The integrity monitor checks transport timing and inter-arrival health directly at the boundary. Unlike sections 1–3, these numbers are real, active thresholds in `src/integrity_monitor.py`:

*   **IMU Sample Rate**: Nominal $250\text{ Hz}$ (or $50\text{ Hz}$ in simulation). Maximum inter-arrival timing jitter is **8.0ms**.
*   **GNSS Sample Rate**: Nominal $5\text{ Hz}$ to $10\text{ Hz}$.
    *   **Maximum GNSS Jitter**: **8.0ms** against nominal inter-arrival interval (e.g. 200ms at 5 Hz).
    *   **Maximum GNSS Latency/Gap**: **350ms**.
    *   **Out-of-Order Packets**: $\Delta t \le 0$ is rejected.
*   **GNSS Outage / Timeout**: **1.0s**. If no valid GNSS fix is received within $1.0\text{s}$ of the current IMU sample, the trust state immediately drops to `LOST`.

---

## 5. Out-of-Envelope Watchdog Behavior — partially implemented

**What's actually implemented today:**
1.  **State Transition**: When a GNSS timing anomaly (jitter/latency) or an
    innovation/CUSUM spike occurs, `apply_monitor_state()` does transition
    the trust state to `DEGRADED` or `UNTRUSTED` (or `LOST` on GNSS
    timeout) — this part is real and verified.
2.  **Reason Code**: Not implemented. `reason` is a hardcoded empty-string
    placeholder everywhere in the pipeline (`src/ekf.py`,
    `src/integrity_monitor.py`) — no reason-code string, including
    `HIGH_DYNAMICS_OUT_OF_ENVELOPE`, `GNSS_TIMING_JITTER`, or
    `GNSS_TIMEOUT`, is ever attached to an output row today. A customer
    demo or talk track should not claim these codes exist yet.
3.  **Roll/pitch/rate/velocity dynamics (sections 1–3)**: Not checked at
    all — there is no code path that reads attitude or velocity to decide
    envelope violation. Only GNSS timing (section 4) and NIS/CUSUM
    innovation size currently drive state transitions. A high-dynamics
    maneuver is only caught today if it happens to also produce a large
    position innovation — not detected directly.

**Correct framing for now**: the watchdog correctly degrades on GNSS
timing problems and large innovations, which is real, tested, and
customer-demonstrable. Attitude/rate-based envelope detection and
reason-code output are the next things to build, not shipped behavior —
track as follow-up work rather than presenting as done.
