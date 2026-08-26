# Our EKF vs. PX4's Own Estimate

Week 3 deliverable: "Compare against PX4's own estimate — document
disagreement, don't claim superiority yet."

## Data

Real PX4 SITL flight, `run_01.ulg`. Full-range yaw (-179.9° to 179.9°,
359.9° range) — the vehicle turned through essentially every possible
heading during the flight. Genuine translational and rotational motion,
not a hover test.

Reproducible via `scripts/compare_against_px4.py <path-to-log>`.
Raw output saved to `experiments/px4_estimate_comparison/`.

## Results

| Comparison | RMSE | Max |
|---|---|---|
| PX4 estimate vs. ground truth | 50.13 cm | 180.74 cm |
| Our EKF vs. PX4 estimate | 866.84 cm | 2395.65 cm |

Matched rows: 24,155 / 27,010 (89.4%).

**Column-naming caveat**: `run_experiment_from_ulog()` reuses the
existing `metrics.json`/`raw_df` schema (`true_x`, `true_y`,
`rmse_pos_m`, etc.) for this comparison by pointing `groundtruth_topic`
at `vehicle_local_position` (PX4's fused estimate) instead of
`vehicle_local_position_groundtruth` (simulated truth). The column names
say "true" but hold PX4's estimate in this run — not ground truth. Don't
quote `experiments/px4_estimate_comparison/metrics.json`'s numbers
without this context.

## Interpretation

**PX4's own estimator is accurate on this flight** — 50cm RMSE against
real ground truth is a normal, healthy result. PX4 is not the source of
the disagreement below.

**Our EKF disagrees with PX4 by roughly 17x more than PX4 disagrees with
ground truth** (866.84cm vs. 50.13cm). If our filter were simply
"somewhat less accurate" than PX4's, disagreement in the tens-of-cm-to-
low-meters range would be expected — comparable to, or a bit above,
PX4's own error. An order-of-magnitude gap on a flight with a full yaw
range points at a structural cause, not ordinary filter noise or tuning.

### Leading hypothesis: unrotated body-frame acceleration

`docs/internal_interfaces.md` documents that IMU acceleration is
expected in the body frame (`[forward, right]`) and requires a yaw
rotation to reach the NED world frame (`[north, east]`) our EKF assumes:
north = cos(yaw) * forward - sin(yaw) * right
east = sin(yaw) * forward + cos(yaw) * right

`src/px4_conversion.py`'s `convert_imu_samples()` does not perform this
rotation — body-frame acceleration is passed through directly into
`ImuMeasurement.ax/ay`. `src/ekf.py`'s own docstring already flags this
as a deliberate Week 1 simplification ("IMU accel is treated as already
expressed in the world/NED frame... fine as long as the platform doesn't
rotate") — valid against synthetic data, which never yaws, but likely
invalid here, where the vehicle yaws through the full compass.

**This is a hypothesis, not a confirmed root cause.** It has not been
isolated from other possible contributors (e.g. gravity compensation,
which is also not applied — `sensor_combined`'s acceleration is
non-gravity-compensated per `docs/px4_raw_vs_fused.md`).

### Suggested follow-up to confirm

Two options, cheapest first:

1. **Correlate existing data**: plot per-timestep disagreement (from
   `raw_data.csv` + `estimate.csv`, already generated) against yaw over
   time for this same flight. A visible correlation between disagreement
   spikes and rapid yaw change would support the hypothesis without a
   new SITL run. (`scripts/plot_disagreement_vs_yaw.py` — not yet run.)
2. **Re-run against a near-zero-yaw log** (e.g. a hover test with <0.1m
   horizontal drift). If the hypothesis is correct, EKF-vs-PX4
   disagreement on that flight should drop dramatically, toward
   something much closer to PX4's own error floor.

## Explicitly not claimed

This document does not claim our EKF is more or less accurate than PX4's
onboard estimator. The disagreement is real and substantial; its root
cause is a strong hypothesis backed by the yaw-range/disagreement
pattern, not yet isolated by a controlled comparison.

## Update (2026-08-25): hypothesis confirmed, fix implemented

Person N ran suggested follow-up 2: a controlled takeoff/land log
(`07_13_30.ulg`) where yaw stays essentially constant (~95.8°) after
initial heading initialization, instead of the full 360° range above.

| Comparison | `run_01.ulg` (full yaw) | `07_13_30.ulg` (~constant yaw) |
|---|---|---|
| Our EKF vs. PX4 estimate | 866.84 cm | **3.56 cm** |
| PX4 estimate vs. ground truth | 50.13 cm | 2.82 cm |

The disagreement collapsed ~244x when yaw stopped changing — exactly
what the unrotated-body-frame-accel hypothesis predicts, and strong
enough to treat the hypothesis as confirmed rather than merely
supported.

**Fix implemented** in `src/px4_adapter.py`/`src/px4_conversion.py`
(Person D): `load_attitude_yaw_df()` derives yaw from the
`vehicle_attitude` topic's quaternion; `convert_imu_samples()` now
accepts that as an `attitude_df` argument and rotates body-frame accel
into NED using the nearest-in-time yaw before constructing
`ImuMeasurement`, per this doc's rotation formula. `src/runner.py`'s
`run_experiment_from_ulog()` and the real-log scripts
(`scripts/run_real_pipeline.py`, `scripts/check_real_conversion.py`,
`scripts/compare_against_px4.py`) all wire this through automatically
now — no separate opt-in needed for real PX4 logs. Unit-tested against
known yaw angles (`tests/test_px4_conversion.py`,
`tests/test_px4_adapter.py`); full suite green (105 passed/1 skipped).

**Not yet done**: rerunning `scripts/compare_against_px4.py run_01.ulg`
with this fix to report the new EKF-vs-PX4 RMSE on the original
full-yaw flight — no real `.ulg` file is present in this environment
(real logs aren't committed, per `docs/reports_policy.md`). Whoever has
`run_01.ulg` locally should run that command and update this doc's
Results table with the new number before this is treated as fully
closed.

## Update (2026-08-25, continued): the fix alone didn't help — diagnosed, not yet re-fixed

N reran `run_01.ulg` (the original full-yaw flight) with the rotation
fix in place:

| Comparison | Before fix | After yaw-only rotation fix |
|---|---|---|
| Our EKF vs. PX4 estimate — RMSE | 866.84 cm | 889.32 cm (slightly worse) |
| Our EKF vs. PX4 estimate — max | 2395.65 cm | 3428.24 cm (~43% worse) |
| PX4 estimate vs. ground truth | 50.13 cm | 50.13 cm (unchanged, as expected) |

The fix did not reduce the disagreement. Code review confirmed the
rotation formula and yaw derivation match this doc's reference formula
and `docs/coordinate_frames.md`'s sign convention exactly (verified
byte-for-byte, plus unit tests against known yaw angles) — so this
isn't a sign-flip or transposed-matrix bug. The asymmetry between the
RMSE move (~2.6%) and the max move (~43%) also argues against a
uniform formula bug, which would move both by roughly the same
proportion.

**Revised working theory**: the rotation is yaw-only. `sensor_combined`'s
accelerometer is raw, gravity-included specific force
(`docs/px4_raw_vs_fused.md`) — gravity is only ~0 on the body
forward/right axes when the vehicle is level. Any real translational
maneuvering (banking turns, not a hover) puts nonzero roll/pitch,
which projects part of gravity onto forward/right. A yaw-only rotation
doesn't correct for that projection; it just redistributes the
already-gravity-contaminated forward/right values across north/east
differently depending on heading. That's consistent with a
geometry-dependent, sometimes-worse effect rather than a uniform one.

**Diagnostic built (not yet a fix) — `scripts/correlate_disagreement_with_attitude.py`**
(Person D): extracts roll/pitch/yaw per sample
(`src/px4_adapter.py`'s new `load_attitude_rpy_df()`), correlates
per-sample EKF-vs-PX4 disagreement against `|roll|`/`|pitch|`/`|yaw|`,
and separately cross-checks our quaternion-derived yaw against
`vehicle_local_position`'s own `heading` field where present (rules
out a yaw-sign/convention bug independently of code review). Unit
tested with fake ULog fixtures; **not yet run against a real log** —
same environment limitation as above. Whoever has `run_01.ulg` should
run:

```bash
python scripts/correlate_disagreement_with_attitude.py run_01.ulg --plot reports/disagreement_vs_attitude.png
```

and report the correlation numbers and roll/pitch range here.

**Explicit scope decision (2026-08-25):** the actual fix for this —
full 3D-attitude rotation (not yaw-only) and/or gravity compensation —
is deliberately NOT implemented yet. It overlaps Person N's Week4 item
("upgrade to proper 3D state representation") and touches `ekf.py`'s
2D-only frame assumption, so it needs N looped in before being built,
not just diagnosed by D alone. The rotation in `px4_conversion.py`
stays yaw-only for now.

## Update (2026-08-25, staged fix, part 1 of 2): diagnostic confirms roll/pitch, quaternion rotation implemented

N ran the diagnostic against `run_01.ulg`:

- `corr(disagreement, |roll|)` = **0.570**
- `corr(disagreement, |pitch|)` = **0.624**
- `corr(disagreement, |yaw|)` = 0.121
- Roll range: -179.9° to 180.0° · Pitch range: -85.5° to 87.1°
- Yaw cross-check vs. `vehicle_local_position.heading`: mean abs diff
  0.26° (26,997 matched samples), **max abs diff 139.18°**

Disagreement correlates far more with roll/pitch than yaw, supporting
the gravity-contamination theory over a yaw-sign bug (the yaw
cross-check's excellent mean agreement rules that out directly). The
large *max* yaw-cross-check outlier, alongside pitch reaching ~87°, is
its own finding: that's close enough to the ±90° gimbal-lock boundary
that any Euler-angle decomposition (roll/pitch/yaw individually) is
numerically ill-conditioned there — small attitude changes can swing
individually-extracted angles by a lot even though the physical
orientation barely moved. That's a reason to avoid Euler angles for
the rotation itself, on top of the roll/pitch-vs-yaw correlation
result.

**Team decision:** rotate using the raw quaternion directly (no Euler
angles, no gimbal-lock singularity), staged as two independently
measurable steps, gravity compensation deferred until step 1 is
verified:

1. **Plumb the down/Z accel component through.** `interfaces.py`'s
   `ImuSample.accel_body_mps2` was `[forward, right]` only — a
   quaternion rotation needs all three body-frame components, since
   the down term's coefficient in the rotation matrix is nonzero
   whenever there's roll/pitch (exactly the regime being fixed). Added
   `ImuSample.accel_down_mps2` (default 0.0, so old 2D-only
   callers/tests are unaffected); `px4_adapter.py`'s `load_imu_samples()`
   now populates it from `accelerometer_m_s2[2]` (previously dropped).
2. **Quaternion-vector rotation in `px4_conversion.py`.**
   `src/px4_adapter.py` gained `load_attitude_quaternion_df()` (raw
   qw/qx/qy/qz, no Euler conversion). `convert_imu_samples()` now
   rotates using the standard quaternion-to-rotation-matrix formula
   instead of the yaw-only trig formula — mathematically reduces to
   the exact old yaw-only result when roll=pitch=0 (unit tested).
   **No gravity compensation applied yet** — deliberately isolated so
   the rotation's effect can be measured on its own first.

`ekf.py` is unchanged; `run_experiment_from_ulog()` and all real-log
scripts wire the new quaternion attitude through automatically. Full
suite: 117 passed/1 skipped, ruff clean.

**Not yet done (part 2):** rerunning `run_01.ulg` with this quaternion
rotation (still no gravity compensation) to compare against both
baselines — 866.84cm (original, no rotation) and 889.32cm (yaw-only
rotation). No real `.ulg` file in this environment; whoever has
`run_01.ulg` should run `scripts/compare_against_px4.py run_01.ulg`
and report the new RMSE here. **Only if this shows meaningful
improvement should gravity compensation be attempted next** — per
team decision, not before.

## Update (2026-08-25, staged fix, part 2 of 2): quaternion rotation confirmed as a real, partial contributor

N reran `run_01.ulg` with the quaternion rotation (still no gravity
compensation):

| Comparison | Original (no rotation) | Yaw-only rotation | Full quaternion rotation |
|---|---|---|---|
| Our EKF vs. PX4 estimate — RMSE | 866.84 cm | 889.32 cm | **627.27 cm** (−27.6% vs. original) |
| Our EKF vs. PX4 estimate — max | 2395.65 cm | 3428.24 cm | **2626.21 cm** |
| PX4 estimate vs. ground truth | 50.13 cm | 50.13 cm | 50.13 cm (unchanged, as expected) |

This is a meaningful, real improvement — confirms the incomplete
(yaw-only) rotation, not the rotation approach itself, was the problem
with the first fix. It also confirms this is **not the whole story**:
627.27cm is still >12x PX4's own 50.13cm error floor, so a substantial
gap remains even with a correct, gimbal-lock-free 3D rotation applied.

**Per team decision, gravity compensation is the next candidate
contributor** (`sensor_combined`'s accel is still raw, non-gravity-
compensated specific force — docs/px4_raw_vs_fused.md), to be
implemented and measured as its own isolated change, not bundled into
this rotation result, so its individual effect on the remaining
627.27cm is measurable rather than conflated with the rotation fix.
Other remaining-gap candidates not yet ruled out: the 2D linear-KF
model's structural simplicity vs. PX4's full EKF2, and the still-open
2.3% GNSS/IMU timestamp-matching gap noted earlier in this file.

## Update (2026-08-25, revised direction): gravity compensation ruled out by construction

Before implementing gravity compensation, the team re-derived what it
would actually change: NED's down axis is *defined* as the local
vertical, so the gravity vector expressed in NED has zero north/east
component (`g_NED = [0, 0, +9.81]`). The standard nav equation is
`a_world = R·f_body + g_world` — since `g_world`'s horizontal
components are exactly zero, adding or subtracting gravity, whether
before rotating (in body frame) or after (in NED), **cannot change the
north/east output**, only the down component. `_rotate_body_to_ned_horizontal()`
doesn't even compute or return a down component — the 2D EKF never
reads it. Given the rotation is now exact (full quaternion, not an
Euler approximation), gravity compensation is mathematically
guaranteed to be a no-op on this pipeline's `ax`/`ay` output.
**Decision: do not implement gravity compensation.** This only becomes
relevant once the model is genuinely 3D and something downstream
consumes the vertical axis — Person N's territory, not this file's.

**Revised next direction: attitude/IMU timestamp matching staleness,
and correlation of disagreement with angular rate** (not just angle
magnitude). `src/px4_conversion.py`'s attitude matching previously
snapped to the single *nearest* attitude sample (~4ms nominal spacing,
20ms tolerance) — during the fast-rotation segments of `run_01.ulg`
(full yaw range, pitch to ~87°), a few ms of staleness could mean real
rotation error exactly when it matters most.

**Implemented (Person D):**
- `src/px4_conversion.py`: `_match_quaternion()` (nearest-sample)
  replaced with `_interpolate_quaternion()` — SLERP (spherical linear
  interpolation) between the two bracketing attitude samples, giving
  the mathematically correct interpolated attitude instead of
  snapping to whichever sample happens to be closer. Falls back to the
  single nearest sample at the edges of the attitude stream's range;
  drops a timestamp (rather than guessing) if either bracket is
  farther than tolerance — same "don't feed the estimator a guess"
  policy as before.
- `scripts/correlate_disagreement_with_attitude.py`: new
  `compute_angular_rate_df()` — angular rate (rad/s, any axis, via
  quaternion geodesic angle between consecutive attitude samples
  divided by dt) — plus `corr(disagreement, angular_rate)` printed
  alongside the existing roll/pitch/yaw correlations. Tests the
  staleness theory directly: if disagreement tracks rotation *speed*
  (not just angle), that's evidence for a timing-related contributor.
- Unit tests: SLERP correctness (endpoints, midpoint of a known
  rotation, shortest-path handling across the quaternion-negation
  hemisphere), interpolation vs. edge-fallback vs. drop-on-gap
  behavior, and angular-rate computation against a hand-computed known
  rate. Full suite: 126 passed/1 skipped, ruff clean.

## Update (2026-08-25, resolved): SLERP made no difference; the gap is one violent maneuver, not a general effect

The user supplied `run_01.ulg` directly, so this was run for real
(not relayed) — `scripts/compare_against_px4.py run_01.ulg` and
`scripts/correlate_disagreement_with_attitude.py run_01.ulg --plot ...`.

**SLERP interpolation changed nothing**: RMSE 627.27cm, max
2626.21cm — identical to N's nearest-match result to two decimal
places. This rules out attitude-timestamp staleness as a meaningful
contributor (at least at the ~4ms native attitude rate / 20ms
tolerance used here) — the theory was reasonable but the data doesn't
support it.

**`corr(disagreement, angular_rate)` = 0.512** — comparable to the
roll/pitch correlations. But the angular-rate data itself carries a
red flag: peak rate hit **5046 deg/s** (~14 rev/s), physically
impossible for a real quadrotor, consistent with `vehicle_attitude`'s
already-documented duplicate-publication-timestamp issue
(`docs/px4_topic_mapping.md` §5). So this correlation number is
somewhat confounded by a data-quality artifact, not clean evidence of
a separate causal factor.

**The actual answer, found by inspecting the diagnostic plot**
(`reports/disagreement_vs_attitude.png`): the huge disagreement
spikes (up to 26m) are concentrated entirely in one ~30-second window
of the ~108-second flight (t≈20-50s), where roll/pitch swing through
their full ±180°/±87° range and angular rate spikes into the
thousands of deg/s — a genuinely violent maneuver (or SITL stress
test), not normal flight. Quantified directly:

| Segment | Samples | RMSE | Max |
|---|---|---|---|
| t=20-50s (violent maneuver + decay) | 29.5% | **1152.65 cm** | 2626.21 cm |
| Rest of the flight (t<20s, t>50s) | 70.5% | **49.56 cm** | 156.15 cm |

That one window carries **99.6% of the total squared error**. Outside
it — including through later, more ordinary yaw maneuvers around
t≈72s and t≈85s that don't elevate disagreement at all — our EKF's
accuracy (49.56cm RMSE) is essentially identical to PX4's own error
floor against ground truth (50.13cm). A simple angular-rate threshold
(100°/s, `scripts/correlate_disagreement_with_attitude.py --high-rate-threshold-degps`)
splits it less cleanly (57.4%/42.6%) because it only catches the
instant of high rotation, not the decay tail afterward where the
filter is still working off state error accumulated during the
violent segment via normal EKF integration/convergence dynamics -
the time-window view is the more representative one.

**Conclusion**: the quaternion rotation fix (866.84cm -> 627.27cm) is
correct and sufficient for normal flight. The remaining aggregate gap
isn't a lingering bug in the conversion pipeline - it's one extreme,
high-dynamics maneuver segment that a 2D linear KF was never going to
track as well as PX4's full nonlinear 3D EKF2 can. Whether that
maneuver is representative of real customer flights (worth further
estimator work) or an edge-case stress test (acceptable, document and
move on) is a product/scope call for the team, not an engineering bug
to keep chasing in `px4_conversion.py`.

**Tooling added for this**: `scripts/correlate_disagreement_with_attitude.py`
gained `rmse_by_angular_rate_threshold()`, printed as part of `main()`'s
output, so this breakdown is reproducible on any log without a one-off
script. Unit tested. Full suite: 128 passed/1 skipped, ruff clean.

## D's recommendation (2026-08-26, pending full-team confirmation): documented operational envelope limitation

**Correction (2026-08-26):** this section originally read "Team
decision" and described the call below as resolved. It wasn't a
full-team decision — it was D's (and Claude's) reasoning, not
literal H/A/H sign-off, and N in particular owns the estimator this
most directly affects. Recording it here as a recommendation pending
that confirmation, not a settled decision.

The open scope call above — is the ~30s violent-maneuver window
representative of real customer flights, or an edge-case stress test —
has a proposed answer, not yet confirmed by the team: **treat it as
outside the 2D EKF's operational envelope, not as a defect to keep
chasing.**

Stated explicitly as a limitation: this project's 2D linear EKF is not
expected to track extreme multi-axis attitude excursions (roll/pitch
swinging through their full range, angular rate in the hundreds of
deg/s) as accurately as PX4's own full nonlinear 3D EKF2. Outside that
regime — the 70.5% of `run_01.ulg` covering normal flight, including
ordinary yaw maneuvers — the 2D EKF's accuracy (49.56cm RMSE) already
matches PX4's own error floor (50.13cm) almost exactly. The gap is a
scope boundary of a 2D linear filter facing 3D dynamics, not a bug in
`px4_conversion.py` or `ekf.py`.

This recommendation is consistent with, and reinforces, two related
calls proposed the same day (also pending confirmation, not settled):

- **Freeze the 2D EKF's parameters for v0** — no further tuning chases
  this gap; the filter is considered solid for its stated operational
  envelope. See `ROADMAP.md`'s Person N Week4 section.
- **Keep `EKF3D` (`src/ekf_3d.py`) a standalone, unwired prototype for
  v0** — extending coverage into this maneuver regime is exactly what a
  3D estimator is for, but wiring it into the real pipeline now would
  mean reopening the topic/field mappings just unified this sprint
  (`docs/px4_topic_mapping.md` §4) to add 3-axis gyro, barometer, and
  magnetometer inputs. That's real, separate integration work, not a
  fix to this investigation — deferred as a future decision, not
  something this maneuver gap forces.

## Related findings surfaced during this work

- `load_local_position_df()`'s `require_valid=True` default previously
  assumed `vehicle_local_position_groundtruth`'s `xy_valid` flag is set
  from t=0. On real SITL data, `xy_valid` was `0` for every groundtruth
  sample across multiple logs checked. Flagged to D/H and since fixed:
  `run_experiment_from_ulog()` now auto-defaults
  `reference_require_valid=False` for the groundtruth topic specifically
  (confirmed independently by D/H against a separate real log).