# Estimator Design — Week 1

## 1. State representation (2D)

```
x = [px, py, vx, vy, bax, bay]^T
```

| Symbol | Meaning | Frame / units |
|---|---|---|
| `px, py` | Position | local NED, metres (x=north, y=east) |
| `vx, vy` | Velocity | local NED, m/s |
| `bax, bay` | Accelerometer bias | m/s² |

**Why bias is in the state:** accelerometer bias integrates twice (once into
velocity error, again into position error), so an unmodeled bias causes
position error that grows quadratically with time even for a perfectly
stationary object. Estimating it lets GNSS corrections indirectly learn and
remove it, rather than letting it silently accumulate.

**Why velocity is in the state:** position can't be propagated from
acceleration in a single step — acceleration integrates to velocity,
velocity integrates to position. Velocity is also what lets the filter
"coast" smoothly between GNSS fixes instead of jumping only when a fix
arrives.

**Why not integrate GNSS directly:** GNSS is low-rate (5 Hz here) and noisy
(σ ≈ 1.5 m in the healthy scenario). Used alone it produces a jumpy,
noisy position track with no velocity estimate. The IMU runs at high rate
(50 Hz) and captures motion smoothly but drifts on its own due to bias.
Fusing the two gives the IMU's smoothness between fixes, corrected
periodically by GNSS's absolute (if noisy) position truth.

## 2. Coordinate frames and a Week-1 simplification

- **Body frame**: axes fixed to the vehicle; this is what a real IMU
  measures acceleration in (see `src/data_io.py` docstring: accel is
  body-frame).
- **World / NED frame**: the fixed local frame GNSS positions are expressed
  in (x=north, y=east, z=down once altitude is added). Chosen over ENU to
  match standard flight-controller convention (PX4/ArduPilot both default
  to NED internally), which matters once this integrates with real
  hardware in a later milestone.

**Week 1 assumption:** the state has no orientation, so `predict()` treats
IMU accel as if it's already in the world/NED frame — i.e. body frame and
world frame are implicitly assumed identical. This is only valid if the
platform doesn't rotate. It's a deliberate simplification, not an oversight
— see the upgrade path below for what changes once it's no longer true.

**Note on this being a 2D-only model today:** since there's no z-axis yet,
switching between ENU and NED currently only changes axis *labels* (which
of `px`/`py` is "north" vs "east") — no matrices change. It becomes
consequential once altitude is added: NED's z points down, so gravity
compensation (`a_world = R(q) * a_body ± g`, see section 6) needs its sign
checked against this convention specifically, not assumed from ENU
intuition.

## 3. IMU propagation

```
a_true   = a_measured - b_a
v_{k+1}  = v_k + a_true * dt
p_{k+1}  = p_k + v_k * dt + 0.5 * a_true * dt^2
b_{k+1}  = b_k                (random walk, handled via process noise Q)
```

This is linear in the state (no rotation to make it nonlinear), so
`src/ekf.py`'s `predict()` is implemented as a linear Kalman filter step:

```
x_{k+1} = F x_k + B a_measured_k + w_k,   w_k ~ N(0, Q)
```

with `F` and `B` as defined in `EKF._F_B()`. It becomes a genuine *Extended*
KF once orientation is added (see below), because rotating body-frame accel
into world frame via a rotation matrix/quaternion is nonlinear in the state.

## 4. Measurement model (GNSS)

```
z_k = H x_k + v_k,   v_k ~ N(0, R)
```

`H` picks out `[px, py]` — GNSS gives position only, not velocity or bias
directly. This is why velocity and bias are only corrected *indirectly*,
through the covariance cross-terms the Kalman gain builds up over repeated
updates (see Week 1 results below for what that looks like in practice).

## 5. Noise model

- **Process noise (Q)**: uncertainty in the motion model itself — the bias
  isn't really perfectly constant, IMU noise isn't perfectly captured by a
  simple accel-noise term, etc. Larger Q → filter trusts its own prediction
  less, leans more on each GNSS correction.
- **Measurement noise (R)**: GNSS position noise (σ² on the diagonal).
  Larger R → filter trusts GNSS less, leans more on IMU-driven prediction
  between fixes.
- Default noise parameters in `EKF.__init__` (`accel_noise_std=0.05`,
  `gnss_noise_std=1.5`) match `SimConfig`'s healthy-scenario values in
  `src/simulator.py`. `bias_noise_std=0.01` is a Week-1 placeholder — small
  by design since bias should drift slowly — with no dedicated calibration
  yet.

## 6. 3D and orientation upgrade path (documented, not implemented Week 1)

The state extends from 6 to (at least) 9 elements for 3D translation:

```
x_3D = [px, py, pz, vx, vy, vz, bax, bay, baz]^T
```

`F` and `B` extend the same way — every 2D block above just gains a third
(z) row/column following the identical pattern. This part is mechanical.

The part that isn't mechanical is **orientation**. Once the platform can
rotate, IMU accel is measured in the body frame and must be rotated into
world frame before the propagation equations above apply:

```
a_world = R(q) * a_body ± g
```

where `R(q)` is the rotation matrix from a quaternion (or Euler angles)
`q`, and `g` is gravity (irrelevant in the current 2D horizontal-only
model, but not once vertical motion is real). **The sign is deliberately
left as `±` here** — under NED, `z` points down and gravity's vector
points in `+z`, which is the opposite of the ENU convention most textbook
derivations assume; this needs to be derived carefully against NED
specifically (and validated against a stationary-IMU test case) when this
section is actually implemented, not copied from an ENU-based reference.
This is what makes the model
genuinely nonlinear and turns the filter from a linear KF into an EKF in
the literal sense — `R(q)` isn't linear in `q`, so the Jacobian used in the
covariance propagation step (`F`) has to be derived rather than just
written down directly the way it was for the current linear model.

Practically, this means:
- State grows to include a quaternion (4 more elements, or 3 for a
  minimal/error-state rotation representation).
- Gyroscope data (already reserved as `gz` in `src/data_io.py`'s
  `ImuMeasurement`, currently unused) becomes the propagation input for
  orientation.
- `F` must be recomputed as a true Jacobian (∂f/∂x) rather than the
  constant matrix used today.
- Gyro bias likely gets added to the state for the same reason accel bias
  is there now.

None of this is implemented yet — it's scoped here so Week 1's model is
understood as a deliberate subset of the eventual system, not a different
one that needs to be thrown away.

## 7. Week 1 results (healthy scenario)

Full run (0-60 s), `SimConfig` healthy scenario, seed 42:

| Metric | Value |
|---|---|
| RMSE position | 0.81 m |
| Max position error | 3.23 m (during startup transient) |
| RMSE velocity | 0.81 m/s (dominated by startup transient) |
| Steady-state (t > 10s) RMSE velocity | 0.17 m/s |

**Startup transient, explained:** the filter's initial state has zero
velocity, but the healthy scenario's true trajectory starts at a constant
5 m/s. GNSS measures position only, so velocity is corrected *indirectly*
via the covariance cross-terms — it takes ~2-10 seconds of GNSS updates for
that correlation to build up enough to pull velocity into line. This is
expected behavior for a position-only-measurement filter, not a bug. See
`tests/test_ekf.py::test_velocity_error_converges_after_warmup`, which
checks steady-state error rather than the whole run for exactly this
reason.

## 8. Open items

- [x] Frame convention: **NED** locked repo-wide (x=north, y=east,
      z=down), matching `src/data_io.py`. Chosen over ENU for
      flight-controller compatibility (PX4/ArduPilot default to NED).
      Only affects axis labeling today (2D model); becomes load-bearing
      once altitude/gravity compensation is added (see section 6 caveat
      on the `±g` sign).
- [ ] Calibrate `bias_noise_std` against real or more realistic simulated
      bias dynamics (currently an unvalidated placeholder)
- [ ] Consider warm-starting velocity from the first two GNSS fixes to
      shorten the startup transient, if Week 2 fault scenarios need faster
      convergence
- [x] 3D/orientation implementation itself — implemented Week 4
      (2026-08-25), `src/ekf_3d.py`. See section 9 below for what
      changed from this section's original sketch and what's still
      not done.

## 9. Week 4: 3D/orientation implemented as a new module, not in-place

Implemented as `src/ekf_3d.py` (`EKF3D` class), not as changes to
`src/ekf.py`. `src/ekf.py` is byte-for-byte unchanged. Reasoning:
the entire real-log/synthetic-scenario pipeline validated this sprint
(the 866.84cm → 627.27cm EKF-vs-PX4 investigation, `docs/px4_comparison.md`,
every Week1-4 benchmark) depends on `EKF`/`run_estimator()`'s exact
current behavior — rewriting in place risked silently regressing
already-validated results for no benefit, given the new capability
isn't wired to a data pipeline yet anyway (see below). N/the team can
review `ekf_3d.py` and decide whether/how to merge or supersede the
2D filter.

**State**, extending this section's original 9-element sketch to 16:
```
x = [px, py, pz, vx, vy, vz, bax, bay, baz, qw, qx, qy, qz, bgx, bgy, bgz]^T
```
Position/velocity/accel-bias extended to 3D exactly as sketched
("mechanical", per this doc's original wording). Orientation added as
a full quaternion (not the minimal 3-element error-state alternative
this section also mentioned) plus gyro bias, per the original sketch.

**Gravity sign**, resolved per this section's explicit caveat ("needs
to be derived carefully against NED specifically... when this section
is actually implemented"): `a_world = R(q) @ a_body_true + g_NED` with
`g_NED = [0, 0, +9.81]` (down-positive). Verified: at rest and level,
raw specific force ≈ `[0,0,-9.81]` (matches `docs/px4_raw_vs_fused.md`'s
measured value), giving `a_world = [0,0,-9.81] + [0,0,+9.81] = 0` —
correctly zero true acceleration for a stationary vehicle. Same
NED-down-positive convention already real-log-validated in
`src/px4_conversion.py` this same sprint.

**Jacobians: numeric, not analytic.** This section anticipated
"`F` must be recomputed as a true Jacobian... has to be derived rather
than just written down directly." Implemented via central finite
differences of the single, literally-written process/measurement
functions, rather than a hand-derived analytic Jacobian — a deliberate
correctness-first choice for a from-scratch 16-state nonlinear filter,
where a hand-derived Jacobian is easy to get subtly wrong in ways hard
to catch by testing alone. See `src/ekf_3d.py`'s module docstring for
the full reasoning and the performance tradeoff (negligible at this
project's data rates).

**Sensors added**: `EKF3D.update_baro()` (direct altitude measurement,
no pressure/temperature model) and `EKF3D.update_mag_heading()`
(tilt-compensated heading, not full 3-axis field fusion — see
`docs/magnetometer_failure_modes.md`, written first per ROADMAP's
requirement).

**Known simplification, confirmed by testing, not just theoretical:**
this is a full-quaternion (not error-state) EKF — the quaternion block
of `P` is over-parameterized (4 elements for 3 rotational DOF).
`tests/test_ekf_3d.py` found this causes real instability under
specific conditions (repeated aggressive corrections with large
initial quaternion uncertainty can diverge rather than converge). A
single update behaves correctly. Worth a proper error-state
formulation before this goes beyond prototype status.

**Explicitly not done**: wiring `EKF3D` to `src/simulator.py` (2D-only,
generates no gyro/attitude/altitude/magnetometer data) or the real PX4
pipeline (`src/px4_adapter.py` currently only carries yaw-rate gyro,
not the full 3-axis `gx/gy/gz` this class needs, and there's no
barometer/magnetometer ingestion at all). That's a separate,
larger integration task touching `data_io.py`/`interfaces.py`/
`simulator.py` — shared, foundational schemas — needing its own team
decision, not something to bolt on silently alongside the estimator
math itself. `EKF3D.predict()` takes plain body-frame accel/gyro
arrays directly (matching how `EKF.predict()` already works), so it's
complete and testable in isolation without resolving that question
first.
