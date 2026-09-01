# Person N — Week 2 External Data & Navigation Review Report

**Author:** Person N  
**Date:** 2026-09-01  
**Status:** Completed & Verified  

**Integration note (Person D, 2026-09-01):** merged from `origin/person_n`
after independently rerunning `scripts/review_external_logs.py` against
the same 8 logs — every number in the table below reproduced exactly.
One gap found and corrected here, not a fabrication: the script's own
`data_integrity_pass` check (requires IMU rate > 30Hz plus minimum
sample counts) correctly flags `hexarotor_cuavx7pro` as **FAIL** — its
IMU stream runs at only 10Hz, an outlier excluded from every other log
here (187.5–250Hz) — but that FAIL was sitting in the CSV without being
called out in this doc's prose or in the table's "Operating Envelope
Fit" column, which instead only mentioned the (also real, separately
found) PX4 `xy_valid` reference guard. Both are real, independent
reasons this log isn't usable; §2's table and §3.B below now say so
explicitly. Also fixed a `UnicodeEncodeError` crash on the default
Windows console encoding (same class of bug as the one in N's Week 1
`customer_demo.py`) — reproduced here when rerunning the script.

---

## 1. Overview & Objectives

In accordance with Month 2 Week 2 guidelines (*"Review external logs: check frame, units, timestamps, and data provenance; do not tune until data is understood"*), this report characterizes **8 real public PX4 flight logs** (`datasets/real/px4_public/`).

Rather than scoring fault-detection algorithms (which is Person A's track), this review evaluates the **data layer integrity and scope boundary** of the estimator:
1. **Data Provenance & Hardware Diversity:** Hardware revisions, software builds, and airframes.
2. **Schema, Units, and Frame Conventions:** Dual GNSS coordinate representations (`lat`/`lon` int32 vs. `latitude_deg`/`longitude_deg`).
3. **Timestamp Sanity & Rate Characteristics:** IMU rates, GNSS inter-arrival jitter, attitude sampling, and max timing gaps.
4. **2D Estimator Scope & Operating Envelope Fit:** Assessing roll/pitch dynamic bounds ($>15^\circ$) to determine whether planar motion assumptions hold.

---

## 2. Characterization Summary Table

| Log File | Hardware / Build | Duration | GNSS Schema | IMU Rate (Jitter) | GNSS Rate (Max Gap) | Max Roll / Pitch | Operating Envelope Fit |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `fdny_gps_loss_echopilotai` | EchoPilot AI | 232 s | `modern_deg` | 202 Hz (1.7ms) | 8.0 Hz (0.39s) | 20.6° / 8.6° | **IN-SCOPE** (1.8% > 15°) |
| `gps_fail_cubeorange` | CubeOrange | 135 s | `legacy_lat_lon` | 188 Hz (0.9ms) | 10.0 Hz (0.12s) | 10.9° / 8.7° | **IN-SCOPE** (0.0% > 15°) |
| `gps_fail_midflight_px4fmuv4` | PX4FMU V4 | 723 s | `legacy_lat_lon` | 250 Hz (4.2ms) | 5.0 Hz (0.61s) | 43.9° / 43.8° | **OUT-OF-SCOPE** (35.4% > 15°) |
| `healthy_baseline_cuavx7pro` | CUAV X7Pro | 3079 s | `legacy_lat_lon` | 200 Hz (4.5ms) | 1.8 Hz (2.40s) | 14.9° / 25.0° | **IN-SCOPE** (0.7% > 15°) |
| `healthy_baseline_fmuv3` | PX4 FMU V3 | 442 s | `legacy_lat_lon` | 233 Hz (2.1ms) | 2.0 Hz (0.60s) | 18.3° / 19.4° | **IN-SCOPE** (1.4% > 15°) |
| `healthy_baseline_fmuv6x` | PX4 FMU V6X | 710 s | `legacy_lat_lon` | 199 Hz (0.5ms) | 1.8 Hz (1.00s) | 13.4° / 33.1° | **IN-SCOPE** (3.0% > 15°) |
| `hexarotor_cuavx7pro` | CUAV X7Pro | 402 s | `modern_deg` | 10 Hz (133.4ms) | 10.0 Hz (1.00s) | 1.7° / 1.0° | **DATA INTEGRITY FAIL** — IMU rate 10Hz (outlier; below the script's own 30Hz minimum) *and* PX4's own `xy_valid` invalid for the whole flight |
| `multiple_ekf_failures_qav250` | PX4 FMU V6C | 963 s | `modern_deg` | 220 Hz (0.2ms) | 5.0 Hz (0.33s) | 179.5° / 86.5° | **OUT-OF-SCOPE** (37.5% > 15°, Aerobatic) |

---

## 3. Detailed Findings

### A. Coordinate Schemas & Frame Conversions
- **Dual Schema Verification:** 5 of 8 logs use PX4's older `lat`/`lon` (int32 microdegrees), while 3 use `latitude_deg`/`longitude_deg` (float64 degrees). The `px4_adapter.py` schema resolution successfully normalizes both formats into local NED metres without data loss.
- **Reference Origin:** Local origin ($x_0, y_0$) established at the first valid GNSS sample per flight correctly maintains single-precision floating-point stability across trajectories spanning up to 7.8 km.

### B. Timing & Rate Characteristics
- **IMU Rate Diversity:** Real hardware IMU publishing rates vary between 187.5 Hz and 250.0 Hz (compared to synthetic 50 Hz) — with one outlier: `hexarotor_cuavx7pro` publishes at only 10Hz, which is what fails the script's own `data_integrity_pass` check (requires >30Hz). This log should not be used for detector evaluation for this reason alone, independent of the PX4 `xy_valid` guard finding.
- **GNSS Rate Jitter & Gaps:** GNSS update rates on real hardware are non-uniform:
  - High-rate receivers (CubeOrange, EchoPilot): 8–10 Hz with low jitter (<10ms).
  - Standard receivers (FMUv3, FMUv6X, CUAV X7Pro): 1.76–2.00 Hz with inter-arrival jitter up to 120ms and normal baseline gaps up to 2.40s.
  - *Implication:* Static timing thresholds (e.g. fixed 8ms jitter / 350ms gap) fail on healthy hardware; dynamic thresholding derived from measured stream medians is strictly required.

### C. 2D Operating Envelope Assessment
- **Planar Motion Validity:** 6 of the 8 logs operate cleanly within the 2D planar motion assumption ($<15^\circ$ roll/pitch for $>97\%$ of flight duration).
- **Extreme Dynamics / Out-of-Scope Logs:**
  - `multiple_ekf_failures_qav250`: Experienced roll angles up to $179.5^\circ$ (inverted flight) and pitch angles of $86.5^\circ$. 37.5% of flight time was spent outside planar bounds.
  - `gps_fail_midflight_px4fmuv4`: Experienced aggressive banking ($>43^\circ$ roll/pitch, 35.4% out of bounds).
  - *Navigation Rule:* Detector disagreement or degraded performance on these two logs is expected because full 3D body orientation dominates 3D accelerometer projection, violating 2D EKF assumptions.

---

## 4. Recommendations for Week 3

1. **Maintain Envelope Guarding:** Do not treat failure flags on extreme-motion logs (`multiple_ekf_failures_qav250`) as detector flaws; explicitly flag them as `OUT_OF_ENVELOPE`.
2. **Freeze Envelope Bounds:** Formalize $15^\circ$ roll/pitch and $2.0\text{m/s}^2$ Z-acceleration as active boundary checks in `docs/operating_envelope.md`.
3. **Proceed to Week 3 Customer Report:** With real log characterization completed, proceed to Person N's Week 3 task: compiling the customer-specific technical report without algorithm tuning.
