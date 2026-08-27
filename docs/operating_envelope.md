# Operational Flight Envelope Specification (v0 Frozen)

This document defines the exact operational flight envelope of the 2D linear Extended Kalman Filter navigation integrity observer. 

Because the observer utilizes a 2D linear state representation, it is mathematically bounded by assumptions of horizontal, planar flight. Operating the vehicle outside this envelope will result in tracking divergence or false alerts if not handled explicitly.

---

## 1. Attitude Limits (Roll & Pitch)

*   **Maximum Roll Angle ($\phi$)**: $\pm 30.0^\circ$ (absolute value)
*   **Maximum Pitch Angle ($\theta$)**: $\pm 30.0^\circ$ (absolute value)

### Rationale:
Our 2D EKF is designed for horizontal position and velocity estimation. While the ingestion layer now rotates body-frame accelerations to the NED world frame using the full quaternion, the EKF does not model the vertical axis (Down/$z$). 

During banked turns or nose-up/down maneuvers, a portion of the gravity vector projects onto the body forward/right axes. Under high pitch/roll ($>30.0^\circ$), this gravity projection introduces significant vertical accelerations that are not modeled by the 2D filter, leading to large position innovation residuals. Pitch angles approaching the gimbal-lock boundary ($\pm 90.0^\circ$) also make attitude mapping ill-conditioned.

---

## 2. Rotational Dynamics (Angular Rates)

*   **Maximum Angular Rate (Roll, Pitch, Yaw)**: $100.0^\circ/\text{s}$

### Rationale:
High-speed rotations exacerbate small time-matching offsets between the independent IMU and GNSS sensor streams. Even with SLERP attitude interpolation, angular rates exceeding $100.0^\circ/\text{s}$ can cause transient rotation alignment errors. 

Furthermore, real PX4 logs exhibit duplicate-timestamp artifacts on the `vehicle_attitude` topic during extreme rotations ($>5000^\circ/\text{s}$ observed in SITL stress tests), which corrupts the geodesic angular rate calculation.

---

## 3. Linear Dynamics (Velocity & Acceleration)

*   **Maximum Horizontal Velocity ($v_x, v_y$)**: $15.0\text{ m/s}$
*   **Maximum Horizontal Acceleration ($a_x, a_y$)**: $15.0\text{ m/s}^2$ (~$1.5\text{g}$)

### Rationale:
Linear velocity limits are designed to prevent large EKF initialization transients during startup. The filter starts with $v_0 = [0, 0]^T$ and converges via GNSS correction updates over the first 2–10 seconds of flight. High initial velocities exceed the covariance bounds, leading to transient innovation spikes.

---

## 4. Sensor & Timing Specifications

The integrity monitor checks transport timing and inter-arrival health directly at the boundary:

*   **IMU Sample Rate**: Nominal $250\text{ Hz}$ (or $50\text{ Hz}$ in simulation). Maximum inter-arrival timing jitter is **8.0ms**.
*   **GNSS Sample Rate**: Nominal $5\text{ Hz}$ to $10\text{ Hz}$.
    *   **Maximum GNSS Jitter**: **8.0ms** against nominal inter-arrival interval (e.g. 200ms at 5 Hz).
    *   **Maximum GNSS Latency/Gap**: **350ms**.
    *   **Out-of-Order Packets**: $\Delta t \le 0$ is rejected.
*   **GNSS Outage / Timeout**: **1.0s**. If no valid GNSS fix is received within $1.0\text{s}$ of the current IMU sample, the trust state immediately drops to `LOST`.

---

## 5. Out-of-Envelope Watchdog Behavior

When the vehicle's flight states exceed any of these defined boundaries:

1.  **State Transition**: The integrity monitor is designed to transition the trust state to `DEGRADED` or `UNTRUSTED`.
2.  **Reason Code**: The observer outputs a clear, specific reason code:
    *   `HIGH_DYNAMICS_OUT_OF_ENVELOPE`
    *   `GNSS_TIMING_JITTER`
    *   `GNSS_TIMEOUT`
3.  **Correct Watchdog Response**: This behavior is **expected and correct**. When the flight dynamics violate the EKF's assumptions, the watchdog flags the solution as degraded rather than failing silently. It serves as an advisory warning to the flight controller or operator to restrict aggressive maneuvers or ignore the observer's state estimation until the vehicle returns to level, steady-state flight.
