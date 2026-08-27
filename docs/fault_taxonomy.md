# Navigation Integrity Fault Taxonomy (Month 2 Specification)

## 1. Overview and Purpose

Real-world customer failure modes do not arrive with pre-labeled scenario tags. This document defines a systematic fault taxonomy across three primary operational domains:
1. **GNSS Measurement & Constellation Faults**
2. **IMU & Transport Stream Faults**
3. **Filter & Estimator Faults**

For each fault mode, this taxonomy specifies the physical root cause, observable symptoms, relevant PX4 uORB source topics, detection mechanisms, and implementation status.

---

## 2. Taxonomy Matrix

### 2.1. GNSS Measurement & Constellation Faults

| Fault Identifier | Fault Mode | Physical / Environmental Cause | Observable Symptoms & Topics | Detection Mechanism in Observer | Status in v0/v1 |
|---|---|---|---|---|---|
| **GNSS-01** | Complete Dropout / Signal Outage | Tunnel, urban canyon, tree canopy, antenna disconnection, RF jamming | No new packets on `vehicle_gps_position` / `sensor_gps`; fix timeout | Timeout elapsed ($t - t_{\text{last}} > 1.0\text{s}$) $\to$ `LOST` | Shipped (v0) |
| **GNSS-02** | Stale / Frozen Fix | Baseband processor lockup, serial buffer deadlock | Timestamps increment but lat/lon/alt values remain bitwise constant | Inter-sample delta check ($\|\mathbf{p}_k - \mathbf{p}_{k-1}\| = 0$ while dynamic) $\to$ `DEGRADED` | Shipped (v0) |
| **GNSS-03** | Step Position Jump | Multipath reflection, satellite switch, cycle slip, ephemeris update | Instantaneous discontinuity in position coordinates | Instantaneous NIS ($\text{NIS}_k \ge 30.0 \to \text{UNTRUSTED}$, $\ge 15.0 \to \text{DEGRADED}$) | Shipped (v0) |
| **GNSS-04** | Velocity Step Jump | Doppler measurement anomaly, sudden multi-path onset | Large spike in `vel_n_m_s`, `vel_e_m_s` without IMU accel corroboration | Velocity innovation gating / NIS thresholding $\to$ `DEGRADED` / `UNTRUSTED` | Shipped (v0) |
| **GNSS-05** | Slow Position Drift / Ramp | Unmodeled ionospheric/tropospheric delay, slow spoofing ramp | Small persistent residual shift below single-step $\chi^2$ gate | CUSUM accumulator ($S_k = \max(0, S_{k-1} + (\text{NIS}_k - \kappa)) \ge 20/40$) | Shipped (v0) |
| **GNSS-06** | Sudden Accuracy / Variance Degradation | Loss of differential corrections (RTK $\to$ DGPS $\to$ Standard), constellation geometry change | HDOP/VDOP spike, `eph`/`epv` expansion in `sensor_gps` / `vehicle_gps_position` | Metadata variance inflation gating / quality gate $\to$ `DEGRADED` | Planned (Month 2) |
| **GNSS-07** | Inconsistent Position / Velocity | Receiver multi-correlator tracking fault | Integrated velocity does not match position change ($\|\Delta \mathbf{p} - \mathbf{v} \Delta t\| > \epsilon$) | Kinematic consistency check in observer $\to$ `DEGRADED` | Planned (Month 2) |
| **GNSS-08** | Fix-Type Downgrade | Loss of lock, partial constellation obstruction | `fix_type` drops from 3 (3D Fix) or 6 (RTK Fixed) to 0/1/2 | Fix type check (`fix_type < 3`) $\to$ `DEGRADED` / `LOST` | Shipped (v0) |
| **GNSS-09** | Satellite-Count Collapse | Rapid antenna shading, interference burst | `satellites_used` drops below minimum threshold ($N_{\text{sat}} < 6$) | Sat-count health threshold $\to$ `DEGRADED` | Planned (Month 2) |

---

### 2.2. IMU & Transport Stream Faults

| Fault Identifier | Fault Mode | Physical / Hardware Cause | Observable Symptoms & Topics | Detection Mechanism in Observer | Status in v0/v1 |
|---|---|---|---|---|---|
| **STRM-01** | Missing Samples / Intermittent Gaps | UART/SPI buffer overrun, RTOS thread starvation, bus contention | $\Delta t = t_k - t_{k-1} > \Delta t_{\text{nominal}} + \text{tol}$ on `sensor_combined` or `vehicle_gps_position` | Stream health $\Delta t$ bounds check ($\Delta t > 350\text{ms}$) $\to$ `DEGRADED` | Shipped (v0) |
| **STRM-02** | High-Frequency Timestamp Jitter | Non-deterministic interrupt latency, scheduler jitter | High variance in inter-arrival intervals ($|\Delta t - \Delta t_{\text{nominal}}| > 8\text{ms}$) | Inter-arrival jitter threshold $\to$ `DEGRADED` | Shipped (v0) |
| **STRM-03** | Variable Transport Delay / Latency | Buffering in telemetry link, companion computer queue buildup | Packet arrives late relative to physical epoch ($t_{\text{recv}} - t_{\text{sample}} > \tau$) | Sample vs publication timestamp audit + CUSUM residual growth | Shipped (v0) |
| **STRM-04** | Duplicate Timestamps | Driver bug, repeated DMA buffer read | $t_k == t_{k-1}$ with non-zero payload | Non-increasing timestamp check ($\Delta t \le 0$) $\to$ `DEGRADED` / reject | Shipped (v0) |
| **STRM-05** | Out-of-Order Packets | Multi-threaded uORB queue reordering, asynchronous packet routing | $t_k < t_{k-1}$ | Monotonicity check ($\Delta t < 0$) $\to$ `DEGRADED` / reject | Shipped (v0) |
| **STRM-06** | Clock Resets / Epoch Jumps | PTP/NTP step adjustment, timer counter wrap, system reboot | Large discrete timestamp shift ($|\Delta t| > 10\text{s}$) | Epoch discontinuity detection $\to$ re-initialize observer baseline | Planned (Month 2) |
| **STRM-07** | Sensor Bias Drift | Temperature gradient, mechanical stress, aging MEMS silicon | Accelerometer / gyro bias slowly wanders over time | EKF bias state tracking + NIS CUSUM accumulation ($S_k \ge 20$) | Shipped (v0) |
| **STRM-08** | Sensor Clipping / Saturation | High-g shock, aggressive collision, hard landing | `gyro_clipping` / `accelerometer_clipping` flags set on `sensor_combined` | Range thresholding ($\|a\| \ge a_{\text{max}}$) $\to$ `DEGRADED` | Planned (Month 2) |
| **STRM-09** | Constant-Value / Frozen IMU | Sensor ASIC deadlock, SPI lockup | Identical float outputs across consecutive samples | Multi-sample variance check ($\text{Var}(a_{k:k-N}) < \epsilon_{\text{noise}}$) $\to$ `UNTRUSTED` | Planned (Month 2) |
| **STRM-10** | Noise Floor Elevation | Excessive motor vibration, loose frame mount, EMI | Innovation covariance growth, high-frequency residual power | Residual power tracking / variance threshold $\to$ `DEGRADED` | Planned (Month 2) |

---

### 2.3. Estimator & Observer Faults

| Fault Identifier | Fault Mode | Root Cause | Observable Symptoms | Detection Mechanism in Observer | Status in v0/v1 |
|---|---|---|---|---|---|
| **EST-01** | Covariance Collapse | Overconfident process noise tuning ($Q$ under-modeled) | $\mathbf{P}_k \to 0$, filter ignores valid new measurements | Covariance trace floor check ($\text{Tr}(\mathbf{P}_k) < \sigma_{\text{min}}^2$) $\to$ `UNTRUSTED` | Planned (Month 2) |
| **EST-02** | Innovation Divergence | Unmodeled dynamics, persistent unrejected outlier | Monotonically increasing $\text{NIS}_k$ over multiple consecutive updates | CUSUM accumulation ($S_k \ge 40$) $\to$ `UNTRUSTED` | Shipped (v0) |
| **EST-03** | Innovation Oscillation | Heading/yaw misalignment, sign error, severe under-damping | High sign-alternation frequency in residuals $\boldsymbol{\nu}_k$ | Zero-crossing rate on innovation sequences $\to$ `DEGRADED` | Planned (Month 2) |
| **EST-04** | State Discontinuity / Jump | Numerical instability, matrix ill-conditioning | Instantaneous jump in state vector $\mathbf{x}_k$ between consecutive integration steps | State delta bound ($\|\mathbf{x}_k - \mathbf{x}_{k-1}\| > v_{\text{max}} \Delta t$) $\to$ `UNTRUSTED` | Partial (v0, indirect via NIS only) |
| **EST-05** | Uncertainty Under-Reporting | Linearization error, unmodeled non-Gaussian noise | Filter reports small $\mathbf{P}_k$ while actual error exceeds $3\sigma$ bound | Consistency monitoring via CUSUM and external aid comparisons | Shipped (v0) |
| **EST-06** | Premature Fault Clearance | Inappropriate instantaneous recovery before convergence | State jumps back to `TRUSTED` while residuals remain elevated | Hysteresis and minimum recovery dwell window in state machine | Planned (Month 2) |

---

## 3. Observability and PX4 Topic Mapping

The table below maps each fault category to the exact PX4 uORB topic inspected in flight logs (`run_01.ulg`, `07_13_30.ulg`):

```
+----------------------------+---------------------------------------+---------------------------------------+
| Fault Category             | Primary PX4 Topic                     | Observed Fields                       |
+----------------------------+---------------------------------------+---------------------------------------+
| GNSS Quality & Fixes       | vehicle_gps_position / sensor_gps     | fix_type, satellites_used, eph, epv,  |
|                            |                                       | hdop, vdop, timestamp                 |
| IMU Dynamic Measurements   | sensor_combined                       | accelerometer_m_s2[0:2], gyro_rad[2], |
|                            |                                       | timestamp, clipping flags             |
| Attitude & Orientation     | vehicle_attitude                      | q[0:3], timestamp, timestamp_sample   |
| Estimator Residuals        | estimator_innovations / _test_ratios  | gps_hpos[0:1], gps_hvel[0:1]          |
| Estimator Internal Health  | estimator_status_flags / _status      | cs_*, fs_*, reject_*, health_flags   |
+----------------------------+---------------------------------------+---------------------------------------+
```

---

## 4. Multi-Fault Combinations for Evaluation (Month 2, Week 2)

Single-fault scenarios test isolation, but real operations encounter compound failures. The frozen taxonomy defines four specific multi-fault benchmark combinations:

1. **MF-01: GNSS Dropout + IMU Bias Drift** (Simultaneous loss of absolute reference + accelerating dead-reckoning divergence).
2. **MF-02: GNSS Step Jump + Stream Timing Delay** (Measurement offset combined with stale epoch propagation).
3. **MF-03: Stale Fix + Intermittent Sensor Gaps** (Frozen position fix arriving with non-deterministic packet drops).
4. **MF-04: Noise Floor Increase + High-Rate Maneuver** (Vibration-induced variance spike during aggressive banking turn).

These combinations will form the core of the Month 2 Week 2 benchmark expansion package.

---

**Integration note (Person D, 2026-08-27):** the taxonomy and PX4 topic
mapping are solid, well-organized work. Before merging, checked every
"Shipped (v0)" claim against `src/integrity_monitor.py` and `src/ekf.py`
rather than accepting the table at face value. Three were overstated
and corrected above:

- **STRM-06** (clock resets/epoch jumps) — no epoch-discontinuity
  detection or re-initialization logic exists anywhere in `src/`.
  Downgraded to Planned.
- **EST-04** (state discontinuity) — no dedicated state-delta bound
  check exists; a large enough state jump would likely still surface
  indirectly through elevated NIS, so marked Partial rather than
  Planned, but the specific mechanism described (a direct delta-bound
  check) isn't implemented.
- **EST-06** (premature fault clearance) — no hysteresis or minimum
  recovery dwell window exists; `apply_monitor_state()` recomputes the
  trust state fresh each sample from current NIS/CUSUM/timing alone,
  with no memory of how long a state has been held. Downgraded to
  Planned.

Everything else marked "Shipped (v0)" was verified against the actual
code and holds up (NIS/CUSUM gating, stream-health timing checks, GNSS
timeout/fix-type/timing checks, bias-drift tracking via the EKF's
accel-bias state).
