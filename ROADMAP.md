# Roadmap — Month 1 (complete)

**This month's sprint is done — see `ROADMAP_MONTH2.md` for the current
phase.** Kept here as the historical record; every other doc in this
repo that cites a commit hash or specific finding is citing this file's
history, so it isn't being rewritten or archived elsewhere.

One-month sprint. Goal: a software-only navigation-integrity observer for
PX4/ArduPilot, benchmarked against simple thresholds and PX4 status, with
enough customer signal to decide whether to continue.

Mark items done as you finish them: `- [ ]` → `- [x]`. Commit the checkbox
change together with the related code/doc so `git log ROADMAP.md` is a real
record of what shipped and when. See README.md "Roadmap" section for the
exact workflow.

Scope freeze applies the whole month — see README.md. If it's not on this
list, it goes in `later-ideas.md`, not into code.

---

## Week 4 decision gate (applies to everyone)

- [x] Which faults do we detect? / Which faults do we miss? / Detection
      delay measured / False-alarm rate measured — `docs/fault_decision_gate_rollup.md`
      (2026-08-26, H's Week4 completion bundle, checked against source
      docs and confirmed accurate): 6/6 fault types detected, 100%
      synthetic detection, 0% synthetic false alarms, delays 0.20-0.82s
      for step/timing faults and 7.2s for slow bias drift, and —
      correctly not rounded to zero — a ~3.61% false-alarm rate on
      initial convergence against the one real log. Untested:
      simultaneous/multi-fault combinations outside the registered
      scenario set.
- [x] Confidence correlates with actual error? — update (2026-08-25):
      the ~17x EKF-vs-PX4 disagreement's leading hypothesis (unrotated
      body-frame accel) was CONFIRMED by N's controlled-log test
      (866.84cm -> 3.56cm, ~244x), but a first yaw-only rotation fix did
      NOT resolve it on the original `run_01.ulg` (866.84cm -> 889.32cm,
      slightly worse). D's diagnostic (N ran it) found disagreement
      correlates far more with roll/pitch (0.57/0.62) than yaw (0.12),
      and pitch reached ~87° - close to Euler angles' gimbal-lock
      boundary. Team decided: rotate by the raw quaternion directly (no
      Euler angles), staged in two parts. **Part 1 done**: `az` (body
      down-axis accel) now plumbed through `interfaces.py`/
      `px4_adapter.py` (previously dropped), and
      `px4_conversion.py::convert_imu_samples()` rotates using the full
      quaternion instead of yaw-only trig - reduces exactly to the old
      yaw-only result when level (unit tested). No gravity compensation
      yet, by design. **Part 2 done**: N reran `run_01.ulg` with the
      quaternion rotation — RMSE 866.84cm (original) / 889.32cm
      (yaw-only) -> **627.27cm** (−27.6% vs. original), max error
      2395.65cm/3428.24cm -> 2626.21cm. Real, meaningful improvement,
      but still >12x PX4's own 50.13cm error floor — rotation was a
      real contributor, not the whole story. **Gravity compensation
      ruled out** (not deferred, ruled out): NED's down axis is
      *defined* as local vertical, so gravity has zero north/east
      component in NED — with the rotation now exact, gravity
      compensation is mathematically guaranteed to be a no-op on the
      2D `ax`/`ay` the EKF consumes. **Revised direction**: attitude/IMU
      timestamp matching staleness during fast rotation. D replaced
      nearest-sample attitude matching with SLERP interpolation between
      bracketing samples (`px4_conversion.py::_interpolate_quaternion()`),
      and added an angular-rate correlation to the diagnostic script
      (`scripts/correlate_disagreement_with_attitude.py`) to test
      whether disagreement tracks rotation speed, not just angle.
      **RESOLVED**: the user supplied `run_01.ulg` directly and it was
      run for real. SLERP interpolation changed nothing (RMSE identical
      to nearest-match, 627.27cm) - staleness ruled out.
      `corr(disagreement, angular_rate)` = 0.512 but the angular-rate
      data itself has a known artifact (peak 5046°/s, physically
      impossible - matches `vehicle_attitude`'s already-documented
      duplicate-timestamp issue). **Real finding**: the disagreement
      spikes are concentrated in one ~30s violent-maneuver window
      (t=20-50s of 108s) carrying 99.6% of total squared error
      (RMSE 1152.65cm in-window vs 49.56cm outside it - essentially
      matching PX4's own 50.13cm floor). The quaternion rotation fix
      is correct and sufficient for normal flight; the remaining gap
      is one extreme maneuver a 2D linear KF isn't expected to track as
      well as PX4's full 3D EKF2, not a conversion-layer bug. See
      `docs/px4_comparison.md`'s final Update section. Full suite: 128
      passed/1 skipped, ruff clean. **Answer: yes, confidence tracks
      actual error once you separate normal flight from this one
      extreme-maneuver segment.** **Team confirmed (2026-08-26)**:
      accepted as a documented scope boundary (`docs/px4_comparison.md`),
      not chased further — see Person N's Week4 section below.
- [x] What does our system show that PX4 status doesn't? —
      `docs/px4_status_differentiation.md` (2026-08-26): three real,
      already-measured differentiators — faster detection (250Hz vs
      PX4's measured ~1.24Hz `estimator_status_flags`, >99% agreement
      once converged), sub-threshold/accumulating anomalies CUSUM and
      stream-health timing catch that a single-shot status flag can't
      (bias drift at 7.2s, timing faults at 0.24-0.40s), and an
      architecturally independent observer that doesn't rely on the
      EKF to report its own divergence. Explicitly does NOT claim any
      flight-termination/actuator/failsafe-triggering capability - an
      earlier draft proposed that framing and it was dropped as
      contradicting this project's own repeated scope freeze (no
      actuator control, no mission-level failsafe decisions).
- [ ] Does any customer care?
- [ ] Will anyone provide real logs or platform access?
- [ ] Next measurable technical milestone defined
- [ ] Continue / narrow / pivot / stop decision made

---

## Person H — Hardware, embedded, future chip boundary

No hardware or chip fabrication this month. Job is to define the sensor
contract and the future hardware boundary from real software requirements.

### Week 1
- [x] `docs/sensor_contract.md` — units, axes, expected IMU/GNSS rates
- [x] `docs/coordinate_frames.md`
- [x] `docs/timestamp_contract.md`
- [x] `docs/data_rate_budget.md` (coordinate with Person D, who has a first pass) — updated `6d7ecf3` with full measured healthy-scenario rates: IMU 50Hz/GNSS 5Hz confirmed, storage/binary-payload sizing, provisional 110 tx/s throughput requirement. PX4 SITL validation still marked pending (correctly, since no real PX4 data exists yet).
- [x] Study estimator inputs/outputs with Person N — never a dedicated
      Week1 doc, but happened informally and repeatedly in practice:
      H's Week3 PX4 topic/field mapping and rate measurements directly
      fed N's estimator work, N's `docs/px4_raw_vs_fused.md` independently
      cross-checked D's/H's measured-topic findings, and the whole Week4
      17x-disagreement investigation was a running H/N/D exchange over
      estimator inputs (rotation, timestamp semantics, attitude field
      issues). Confirmed 2026-08-26, checking off retroactively.
- [x] ~~BLOCKER: resolve ENU-vs-NED conflict~~ — resolved, team decided
      NED (x=north, y=east), `src/data_io.py`/`metrics.py` updated to match
      `coordinate_frames.md`. Clear for Person N to build the real EKF.

### Week 2
- [x] Add realistic sensor timing errors to fault scenarios (with Person A) — merged `051e20b`. 7 real scenarios live in `AVAILABLE_SCENARIOS` (`gnss_delay_200ms`, `gnss_dropout_5s`, `gnss_jump_5m`, `gnss_stale_fix_10s`, `gnss_timing_jitter_10ms`, `imu_bias_drift_10s`, `healthy`), verified: dropout/jump/stale/bias-drift all correctly `detected=True`, healthy stays `false_alarm=False`, delay/jitter not yet detected (may need threshold tuning). Note: `docs/timing_fault_scenarios.md`'s status table still says "Draft"/all rows "Open" — doc text lags the actual implementation, worth asking H/A to sync it.
- [x] Add sensor dropout/data-loss behavior definition — `docs/sensor_dropout_behavior.md` (`60cc46e`): missing-sample/gap/stale/invalid/duplicate/out-of-order/clock-reset policy, stream-health interface, recovery behavior. Thresholds marked TBD pending PX4 SITL measurements.
- [x] `docs/hw_sw_partition_v0.md` — candidate hardware/software split.
      Full v0 done (`6d1a75c`): candidate selected (Timestamp and
      Stream-Health Monitor), I/O signals, timing/numerical requirements,
      conceptual register map, verification strategy, 15 open questions.
      Note: proposes `src/integrity_observer/conversions.py` as the
      conversion module path — new package structure, confirm with H
      before Week 3 adapter work depends on it.
- [x] Identify high-rate deterministic operations (timestamping, FIFO, innovation calc, thresholding, state machine) — covered in the partition doc's function inventory (§7/§8.2), and now a full dedicated doc: `docs/high_rate_deterministic_operations.md` (`60cc46e`), per-operation hardware-suitability breakdown confirming Timestamp and Stream-Health Monitor as the first candidate

### Week 3
- [x] Map PX4 ULog fields to future hardware inputs — `docs/px4_topic_mapping.md` (`27bccd5`), full per-topic candidate-field mapping across `sensor_combined`, `sensor_gps`, `vehicle_gps_position`, `vehicle_attitude`, `vehicle_local_position`, `estimator_innovations`/`_variances`/`_test_ratios`, `estimator_aid_src_gnss_*`, `estimator_status`, `estimator_gps_status`. All names marked explicitly as candidates, not final. **Resolved 2026-08-26**: `vehicle_gps_position` is the canonical GNSS topic — it's what `px4_adapter.py` already used for the real pipeline, and `px4_measured_topics.md` §5 confirms from real data it carries every field the hardware mapping needs. `src/integrity_observer/px4_mapping.py` (previously on `sensor_gps`) updated to match; see `docs/px4_topic_mapping.md` §4.
- [x] Measure real message rates from SITL — same doc: IMU/`sensor_combined` ~250Hz, `sensor_gps` ~1.008Hz, `vehicle_gps_position` ~31.25Hz, `vehicle_attitude` ~250Hz, `vehicle_local_position` ~125Hz, `estimator_innovations` ~125Hz. Independently corroborates D's/N's earlier measured-rate findings.
- [x] Identify data unavailable through plain MAVLink — `docs/mavlink_gap_analysis.md` (`27bccd5`), careful and well-reasoned: correctly avoids overclaiming "MAVLink can't do this," instead documents specifically which estimator-aid/innovation fields weren't observed as individual MAVLink messages in QGroundControl vs the richer ULog data, and separately flags that QGC-observed MAVLink rates are notably lower than internal PX4 rates (e.g. `ATTITUDE` ~53.7Hz vs `vehicle_attitude` ULog ~250Hz) — a stream-health monitor must not use MAVLink-observed rates as ground truth for internal PX4 timing.
- [x] `docs/future_integrity_coprocessor.md` (only if justified by real data — do not speculate ahead of measurements) — merged `27bccd5`, built on the above two docs' real measurements rather than ahead of them.

### Week 4
- [x] Validate sensor-rate assumptions end to end — Python golden-model
      timestamp/stream-health monitor (`docs/week4_report_H.md`),
      13 unit tests + chronological replay against real PX4/SITL data
      (IMU 66,247 samples, GNSS 8,041 samples): 18 IMU gaps, 1 GNSS
      gap, 1 GNSS stale event correctly distinguished from a gap, 0
      duplicates, 0 out-of-order across the whole real dataset. Gap/
      stale thresholds (8ms IMU, 64ms/96ms GNSS) derived directly from
      Week3's measured median intervals, not assumed. **Caveat**: the
      referenced code (`src/integrity_observer/timestamp_health_monitor.py`,
      `tests/test_timestamp_health_monitor.py`) and sample CSVs aren't
      in this repo or any branch — this is H's own reported result,
      not independently rerun here the way A's `origin/AIML` branch
      was (merged, tests actually executed, two real report bugs
      caught in the process). H should push the actual code so it can
      be verified and merged the same way.
- [x] Companion-computer requirements documented — `docs/companion_computer_requirements.md`
      (2026-08-26, H's Week4 completion bundle). Genuine dedicated
      requirements doc at last: functional requirements, hardware/
      software boundary, interface/timing/processing/memory/reliability/
      deployment-selection requirements, and an explicit deferred-decisions
      list (MCU vs FPGA, exact platform/board, bus/protocol, RAM/power
      sizing, production part numbers). Closes the gap `docs/timestamp_stream_health_monitor_spec.md`
      and `docs/embedded_deployment_constraints.md` both correctly
      deferred but never delivered themselves.
- [x] Hardware decision-confirmation request answered by the team —
      H sent `docs/hardware_decisions_h_week4.md`, nine explicit
      Freeze/Defer/Need-more-evidence questions (threshold-freeze
      timing, `timestamp_sample` handling, `vehicle_attitude`
      inclusion, physical uORB bridge, register-map freeze, platform,
      bus/protocol, final boundary confirmation, pre-RTL gaps). D
      added recommended responses in the same doc (mostly Defer,
      consistent with the customer track having zero signal to
      platform-decide against) — **but these are D's recommendations
      only, not sign-off from H/N/A.** Flagged three remaining concrete
      pre-RTL gaps: H's code/tests/CSVs still aren't in the repo
      (unverified the way A's branch was verified), `timestamp_sample`
      field placement per topic is still unconfirmed, and the §12
      timestamp-vs-Δt integration contract is still open. (A fourth,
      `vehicle_gps_position`-vs-`sensor_gps`, is now resolved — see the
      Week3 item above — so this hardware block's input topic is settled.)
      **Update (2026-08-26): H's completion bundle received, still not
      an actual sign-off.** `docs/hardware_decision_signoff.md`'s Name/
      Date/commit-reference/Signature fields are all blank in the file
      as delivered — the bundle's own intro text described it as
      "FINAL / SIGNED OFF," which the file itself doesn't support (it
      literally ends "READY FOR SIGN-OFF"). None of the three flagged
      pre-RTL gaps are actually closed either: the code/tests still
      aren't in the repo (bundle's `sim/test_timestamp_health_monitor.py`
      is a comments-only checklist, not executable tests — moved to
      `rtl/verification_checklist.md`), `timestamp_sample` field
      placement is still unconfirmed (the audit script arrived but no
      CSVs to run it against), and a **new concern**: the bundle's
      claimed "second independent ULog" reports IMU=27,010/GNSS=3,276
      samples — an exact match to `docs/week3_report_A.md`'s existing
      `run_01.ulg` replay numbers, not obviously a second, independent
      log. Needs confirming with H before the second-log-validation
      pre-RTL item can be considered satisfied. Also received: a
      conceptual RTL module (`rtl/timestamp_health_monitor.sv`) with no
      testbench or simulation evidence — arrived ahead of the sequence
      the team's own docs had agreed to (RTL after the pre-RTL gaps
      close, not before).
      **Scope call (2026-08-26)**: H's actual code/tests are **not
      required for v0 right now** — descoped from "urgent open gap" to
      explicitly deferred, not blocking. The RTL testbench is
      similarly **explicit future scope**, not needed now. Neither is
      being chased further this sprint.
      **Correction (2026-08-26): second-log independence was NOT
      actually confirmed — reopened, then resolved with real evidence.**
      The previous entry here closed this item on a verbal assurance
      ("H is very sure it's independent, ~4 minutes"). H's own follow-up
      bundle's `docs/second_log_validation.md` stated outright:
      `Source: run_01.ulg` — the same flight log used throughout this
      entire project, not a second flight. Reopened on that basis.
      **Then resolved for real**: the user supplied the actual raw
      `.ulg` behind H's *original* Week4 replay directly (`16_11_38.ulg`,
      265.4s — clearly a different flight from `run_01.ulg`'s ~108s). D
      ran the checks independently from raw data
      (`scripts/validate_ulog_thresholds.py`, no pre-converted CSVs, no
      trust in reported numbers): exact match to `docs/week4_report_H.md`'s
      figures. Combined with `run_01.ulg` (a genuinely different flight,
      extensively scrutinized elsewhere in this project), two-flight
      threshold coverage is real. **"Second independent real-log
      validation": closed** — see `docs/second_log_validation.md`'s
      2026-08-26 update for the full record.
      **Sign-off: closed (2026-08-26).** `docs/person_h_week4_signoff.md`
      (H's second bundle) has its fields genuinely populated, unlike
      the earlier blank template — treated as the real sign-off. Its
      one flagged caveat (signing off on the flawed second-log claim)
      is resolved by the above.
      **`timestamp_sample` field placement: closed.** `docs/timestamp_sample_audit.md`
      confirms per-topic presence from real CSV data (`sensor_combined`
      has no `timestamp_sample`; `vehicle_gps_position` and
      `vehicle_attitude` do) — legitimate regardless of the second-log
      issue, since field presence is a topic-schema property, not
      flight-specific.
      **RTL testbench: received, not confirmed passing.**
      `rtl/timestamp_health_monitor_v0.sv` + `rtl/tb_timestamp_health_monitor_v0.sv`
      — a real testbench this time, unlike the first bundle's module-only
      delivery. No HDL simulator is available in this environment to
      actually run it. Manually traced instead (standard non-blocking-
      assignment semantics): the `integrity_state` logic looks like it
      has a one-cycle lag bug that would fail the testbench's own first
      two assertions — see the note in `rtl/tb_timestamp_health_monitor_v0.sv`.
      Not simulator-confirmed either way; still explicit future scope
      per the prior scope call, not blocking v0.
      **What's left on H's side**: nothing blocking. The genuinely
      independent second log is now real, and everything else was
      already closed or explicitly descoped as future work.
- [x] Final output: chip/co-processor concept backed by measured rates + one candidate hardware block (only if the software case supports it) —
      `docs/timestamp_stream_health_monitor_spec.md` (revised,
      decision-resolved iteration) + new `docs/timestamp_monitor_px4_mapping.md`:
      full behavioural spec and PX4 field mapping for the Timestamp &
      Stream-Health Monitor (the candidate block selected back in
      Week2's `hw_sw_partition_v0.md`) — uORB (not MAVLink) as the
      input boundary with reasoning, raw-µs-before-ns-conversion input
      decision, primary-vs-secondary timestamp semantics, thresholds
      derived from Week3 measurements and explicitly runtime-
      configurable, 32-bit saturating counters (no longer TBD), O(1)
      buffering (no FIFO needed), register-map concept, and an
      explicit **freeze decision (§26): "Week4 behavioural/software
      scope is ready to freeze,"** with the one remaining pre-RTL item
      named (second independent real-log validation). Explicitly
      scoped as an observer only (§5.2/§20): no sensor fusion, no
      EKF/actuator involvement, no flight-control authority — matches
      this project's whole-month scope freeze. Same code-verification
      caveat as before (see the Week4 report item above) still applies.

---

## Person N — Navigation and estimation

Owns the estimator math. `src/ekf.py` is currently a placeholder — replace
it, don't just extend it. Nobody else touches this file's math.

### Week 1
- [x] Define the real state vector (start 2D, document 3D upgrade path)
- [x] `docs/estimator_design.md` — propagation + measurement equations
- [x] Working EKF on synthetic trajectory (replacing the placeholder) —
      merged `96d9a8c`, adds accel-bias state, NED-consistent
- [x] Unit tests in `tests/` — `tests/test_ekf.py`, 13 tests
- [x] Ground-truth-vs-estimate error within target on the healthy case —
      RMSE pos 0.81m, steady-state RMSE vel 0.17m/s

### Week 2
- [x] Covariance propagation — done as part of Week 1 EKF delivery
- [x] Innovation / normalized-innovation calculation — `update()` returns NIS
- [x] Measurement gating (reject bad GNSS updates) — merged `a637bfc`, chi-square NIS gating (`CHI2_95_2DOF`), gate off by default (documented reason: breaks healthy-case convergence otherwise), tests cover GNSS update gating
- [x] Define TRUSTED/DEGRADED/UNTRUSTED/LOST transitions with Person A — `src/integrity_monitor.py`, merged `579220a` (see also Person A's Week2 section)
- [x] IMU bias-drift scenario handled — bias is a state variable, tested in `test_bias_estimate_converges_with_gnss_corrections`

### Week 3
- [x] Map PX4 SITL data into estimator schema — `ekf.py` now matches GNSS to IMU via `pandas.merge_asof()` with configurable tolerance (`b9b6372`), resolving the exact-match limitation flagged after D's stage-2 conversion work. Verified: `test_run_estimator_matches_gnss_on_independent_clock` + 60/60 suite passing.
- [x] Run estimator on ULog-derived data — `scripts/run_real_pipeline.py` (`ba3741b`), full ULog→EKF→ground-truth chain. **Result against real log: 76,422/79,822 rows matched (95.7%), RMSE 1.78cm, max error 4.96cm.** Two real bugs caught and fixed during this: a µs/ns timestamp-conversion bug (catastrophic float cancellation, was silently producing 0 matched rows) and a match-tolerance-borrowed-from-wrong-stream bug (ground truth is ~50Hz, tolerance was set from IMU's 4ms dt).
- [x] Compare against PX4's own estimate — document disagreement, don't claim superiority yet — `docs/px4_comparison.md` + `scripts/compare_against_px4.py` (`2edc7a5`). Real flight, `run_01.ulg`, full 360° yaw range. **PX4 vs ground truth: 50.13cm RMSE (healthy, expected). Our EKF vs PX4: 866.84cm RMSE — a ~17x gap**, on a flight with genuine rotation, not just translation. Explicitly not claimed as "our filter is worse" — flagged as a likely structural bug: leading hypothesis is that `px4_conversion.py`'s `convert_imu_samples()` never rotates body-frame accel into the NED world frame the EKF assumes (a documented Week1 simplification, valid for synthetic data which never yaws, likely invalid here). **Hypothesis only, not confirmed** — two concrete follow-ups proposed and not yet run (yaw-vs-disagreement correlation plot; a near-zero-yaw rerun). **This is a real open Week4 risk, not a closed item — see Week4 decision gate below.**
- [x] Confirm which inputs are raw vs already-fused by PX4 — `docs/px4_raw_vs_fused.md` (`b9b6372`), N's independent inspection of the same real log confirms D's `px4_measured_topics.md` findings (sensor_combined @ ~244Hz, non-gravity-compensated accel)

### Week 4
- [x] **Investigate the 17x EKF-vs-PX4 disagreement found in Week3
      (`docs/px4_comparison.md`) before doing anything else this week.**
      N ran the near-zero-yaw rerun follow-up: controlled log
      `07_13_30.ulg` (yaw ~constant at 95.8°) showed disagreement drop
      from 866.84cm to 3.56cm (~244x) — leading hypothesis (unrotated
      body-frame accel) confirmed. D implemented a yaw-based body->NED
      rotation fix in `src/px4_adapter.py`/`src/px4_conversion.py`,
      wired through `run_experiment_from_ulog` and the real-log
      scripts, unit-tested. **But N reran the original `run_01.ulg`
      with the fix and it did NOT help: 866.84cm -> 889.32cm RMSE
      (worse), max error up ~43%.** Code review confirms the rotation
      formula/yaw derivation are correct per `docs/coordinate_frames.md`
      — the rotation was incomplete (yaw-only, ignores roll/pitch-driven
      gravity contamination in the raw, non-gravity-compensated
      `sensor_combined` accel). D's diagnostic
      (`scripts/correlate_disagreement_with_attitude.py`), run by N
      against `run_01.ulg`, confirmed it: disagreement correlates 0.570
      with |roll| and 0.624 with |pitch|, only 0.121 with |yaw|; pitch
      reached ~87° (near Euler angles' gimbal-lock boundary at ±90°,
      also explaining a 139° max outlier in an independent yaw
      cross-check against `vehicle_local_position.heading` despite 0.26°
      mean agreement). **Team decision**: rotate by the raw quaternion
      directly (no Euler angles - avoids the gimbal-lock issue
      entirely), staged so it can be measured in isolation before
      touching gravity compensation. **Stage 1+2 implemented by D**:
      `interfaces.py`'s `ImuSample` gained `accel_down_mps2` (previously
      dropped by `px4_adapter.py`, needed because the down term is
      nonzero in the rotation matrix whenever there's roll/pitch);
      `px4_conversion.py::convert_imu_samples()` now rotates via the
      full quaternion, still with **no gravity compensation** (deferred
      per the staged plan). Reduces exactly to the old yaw-only result
      when level (unit tested). `ekf.py` untouched throughout.
      **Stage 3 done**: N reran `run_01.ulg` — RMSE 866.84cm (original)
      / 889.32cm (yaw-only) -> **627.27cm** (−27.6%), max error
      2395.65cm/3428.24cm -> 2626.21cm. Real improvement, meets the
      "meaningful improvement" bar the team set, but still >12x PX4's
      50.13cm floor — rotation alone doesn't close the gap. See
      `docs/px4_comparison.md`'s Update sections for full detail.
      **Stage 4 (gravity compensation) ruled out, not just deferred**:
      re-derived the physics before implementing - NED's down axis is
      *defined* as local vertical, so gravity has zero north/east
      component in NED by construction. With the rotation now exact,
      adding/subtracting gravity before or after it cannot change the
      north/east `ax`/`ay` the 2D EKF consumes - mathematically
      guaranteed no-op, not something worth spending implementation
      time to confirm empirically. **Stage 5 instead**: attitude/IMU
      timestamp matching staleness. D replaced nearest-sample attitude
      matching with SLERP interpolation between the two bracketing
      attitude samples (`px4_conversion.py::_interpolate_quaternion()`,
      previously `_match_quaternion()` snapped to whichever sample was
      closest), and added an angular-rate correlation to the
      diagnostic script to test whether disagreement tracks rotation
      *speed* (evidence for staleness) rather than just angle
      magnitude. Unit tested (SLERP correctness, interpolation vs.
      edge-fallback vs. drop-on-gap, angular-rate math). `ekf.py`
      untouched.
      **RESOLVED (2026-08-25)**: user supplied `run_01.ulg` directly,
      run for real. SLERP changed nothing (RMSE identical, 627.27cm) -
      staleness ruled out. Angular-rate correlation (0.512) turned out
      confounded by a data artifact (peak 5046°/s, physically
      impossible - matches `vehicle_attitude`'s known duplicate-
      timestamp issue, `docs/px4_topic_mapping.md` §5). **Real answer**,
      found from the diagnostic plot: disagreement is concentrated in
      one ~30s violent-maneuver window (t=20-50s of 108s, roll/pitch
      swinging their full range) carrying 99.6% of total squared error
      (1152.65cm RMSE in-window vs 49.56cm outside it - matching PX4's
      own 50.13cm floor almost exactly). **The quaternion rotation fix
      is correct and complete for normal flight** - the remaining
      aggregate-RMSE gap is one extreme maneuver a 2D linear KF isn't
      built to track as well as PX4's full 3D EKF2, not a conversion
      bug. Added `rmse_by_angular_rate_threshold()` to the diagnostic
      script so this breakdown is reproducible on any log. Full suite:
      128 passed/1 skipped, ruff clean. See `docs/px4_comparison.md`'s
      final Update section for full detail.
      **Team decision (2026-08-26)**: the violent maneuver is treated
      as outside the 2D EKF's operational envelope, not a defect —
      documented as a known scope boundary in `docs/px4_comparison.md`
      rather than kept open as an unresolved investigation. This
      unblocks and reinforces "freeze estimator parameters" below.
- [x] Upgrade to proper 3D state representation (attitude) if not already done
      — implemented 2026-08-25 as `src/ekf_3d.py` (`EKF3D`), a NEW
      module, not an in-place rewrite of `src/ekf.py` (kept
      byte-for-byte unchanged, to avoid risking the already-validated
      2D pipeline this whole sprint's real-log work depends on). 16-state
      (3D position/velocity/accel-bias + quaternion + gyro-bias),
      gravity-compensated body->NED rotation (gravity sign re-derived
      and cross-checked against `src/px4_conversion.py`'s real-log-
      validated work this same sprint), numerically-differentiated
      Jacobians (deliberate correctness-first choice over hand-derived
      analytic ones — see `docs/estimator_design.md` §9 for the full
      reasoning). 24 unit tests, including physics sanity checks
      (stationary vehicle stays put, kinematics match, gyro rotates
      attitude correctly) and a real bug caught and fixed by testing
      (magnetometer heading sign error). Explicitly NOT wired to
      `src/simulator.py` or the real PX4 pipeline — see
      `docs/estimator_design.md` §9 for exactly why and what that
      would need; this is estimator math only, reviewed and decided on
      by the team before any pipeline integration.
      **Team confirmed (2026-08-26, reinforced by the topic-mapping
      resolution above)**: keep `EKF3D` a standalone prototype for v0.
      Now that the 2D pipeline and hardware field mapping are unified
      on one GNSS topic, wiring EKF3D into the real pipeline would mean
      reopening those mappings to add 3-axis gyro, barometer, and
      magnetometer inputs — real integration work, not something the
      violent-maneuver gap (see the Week4 investigation item above)
      forces on its own. Deferred, not ruled out.
- [x] Add barometer only after GNSS/IMU is stable — GNSS/IMU stability
      confirmed this sprint (`docs/px4_comparison.md`'s resolution).
      `EKF3D.update_baro()`: direct altitude measurement (altitude =
      `-pz`), no pressure/temperature model (deliberately out of scope
      — see `src/ekf_3d.py`'s docstring for why). Unit tested.
- [x] Add magnetometer only after documenting its failure mode —
      `docs/magnetometer_failure_modes.md` written FIRST, per this
      item's explicit ordering. `EKF3D.update_mag_heading()`:
      tilt-compensated heading (not full 3-axis field fusion — see the
      failure-modes doc for why). Unit tested, including the tilt-
      compensation math specifically (roll/pitch used, yaw deliberately
      excluded to avoid circularity) — this is exactly where a real
      sign bug was caught and fixed during testing.
- [x] Freeze estimator parameters — **Team confirmed (2026-08-26): the
      team adopted D's recommendation and froze the 2D EKF's parameters
      for v0.** No more tuning. Configuration considered solid,
      reinforced by the `vehicle_gps_position`/`sensor_gps` resolution
      (one less open variable feeding the pipeline) and by documenting
      the violent-maneuver gap as an operational envelope limitation
      rather than an unresolved defect — see `docs/px4_comparison.md`.
      With this, every 2026-08-26 estimator-scope call (freeze
      parameters, keep EKF3D standalone, violent-maneuver scope
      boundary, demo positioning) is now explicitly team-confirmed, not
      just D's/Claude's reasoning.
- [ ] Present estimator in the customer demo — **positioning final,
      team-confirmed 2026-08-26**: `docs/customer_demo_positioning.md`.
      Present the 2D EKF as the residual generator inside a certifiable
      Integrity Watchdog, not as a PX4-competing pose estimator — leads
      with fault-detection numbers (100% recall, 0.00% false alarms,
      250Hz vs. PX4's ~1.24Hz status rate) instead of inviting a
      pose-accuracy comparison we'd lose on the one violent-maneuver
      segment. Consistent with keeping EKF3D standalone and the
      maneuver-scope-boundary call, both also team-confirmed. Still
      unchecked: this is the framing, finalized — not the demo itself,
      which remains gated on the customer track producing someone to
      present to.

---

## Person D (me) — Data, integration, reproducibility

Owns the plumbing everyone else runs their work through. Never touches
`ekf.py` math or invents fault scenarios/thresholds.

### Week 1
- [x] Repository created, pushed, collaborators added
- [x] Python environment + dependency management (`pyproject.toml`, `requirements.txt`)
- [x] `src/data_io.py` — shared schema + experiment save/load contract
- [x] `src/simulator.py` integration into pipeline
- [x] `src/metrics.py` — error metrics + plotting + CLI
- [x] `src/runner.py` — scenario registry + orchestration
- [x] `experiments/run_scenario.py` — CLI entrypoint
- [x] `tests/` — pipeline + runner tests
- [x] CI (`.github/workflows/ci.yml`) — confirmed green
- [x] README scope freeze + quickstart (pytest-first)
- [x] `CONTRIBUTING.md`
- [x] `docs/data_rate_budget.md` (first pass — H to review/extend)
- [x] Fresh clone verified by a teammate
- [x] Linter/formatter wired up (`ruff` or `black`)
- [x] `reports/` policy decided and documented (what gets committed vs stays local)
- [x] **Schema decision: keep both `data_io.py` and `interfaces.py`, layered.**
      `data_io.py`'s `ImuMeasurement`/`GnssMeasurement` stays what
      `simulator.py`/`ekf.py`/`runner.py`/`benchmark.py` actually run on —
      no changes needed there. `interfaces.py`'s `ImuSample`/`GnssSample`
      (H's PX4-facing schema: provenance, stream health, frozen) becomes
      the ingestion-boundary schema for Week 3's PX4/ULog adapter. Adapter
      converts `interfaces.py` → `data_io.py` at the boundary; nothing
      downstream of that boundary changes. Owned jointly by D+H when
      Week 3 adapter work starts.

### Week 2
- [x] Multi-scenario comparison-table harness (reads all experiment dirs, builds one benchmark table)
- [x] Test for the aggregation harness
- [x] Automate running all scenarios in `AVAILABLE_SCENARIOS` in one command — `make simulate-all` / `run_all_scenarios()`
- [x] Detection-delay / false-alarm metrics wired into the comparison table — `compute_detection_metrics()`, live and confirmed working now that Person A's state machine (`integrity_monitor.py`, `579220a`) is merged; healthy scenario confirmed TRUSTED/no-false-alarm across repeated runs
- [x] Every result reproducible from saved config — spot check

### Week 3
- [x] PX4 SITL launch — running via WSL2 + Ubuntu-24.04, `gz_x500` target (visual sim; `none_iris` also available for faster headless runs). Real logs generated (`07_15_53.ulg` 17MB, `07_18_49.ulg` 72MB).
- [x] ULog download/parse (`pyulog`) — confirmed working via `scripts/inspect_ulog.py`/`inspect_ulog_fields.py`, real topic list captured in `docs/px4_measured_topics.md`
- [x] ULog-to-internal-schema converter (stage 1 of 2) — `src/px4_adapter.py`, `4ec2eed`. Maps `sensor_combined`→`ImuSample`, `vehicle_gps_position`→`GnssSample`. 7 unit tests (fake ULog stub) + 1 live test verified passing against the real 72MB log via WSL.
- [x] Stage 2 (interfaces.py → data_io.py) — `src/geodetic.py` + `src/px4_conversion.py`, `04c56d2`. Geodetic lat/lon→north/east conversion, relative-time conversion anchored to a shared t0. Full round trip verified against the real log: 79,822 IMU + 9,905 GNSS samples, sane cm-scale displacement. Flagged (not fixed): 2.3% of real GNSS timestamps won't exact-match an IMU `t` in `ekf.py`'s current lookup — N's call on nearest-match/interpolation/accept.
- [x] Replay from ULog — `run_experiment_from_ulog()` in `src/runner.py`
      (`7a8d78b`). Promotes N's proven `scripts/run_real_pipeline.py`
      chain into a first-class runner entry point: writes the same
      artifact contract synthetic scenarios use (config/raw/estimate/
      metrics/gnss/plot), so a real-log replay works with the existing
      `load_experiment()`/benchmark tooling instead of being a one-off
      script. `groundtruth_topic` is swappable to `vehicle_local_position`,
      which reuses this same path for N's still-open Week3 item below
      ("compare against PX4's own estimate") — not yet run that way on a
      real log, just wired and tested. CLI: `--ulog`/`--reference-topic`
      on `experiments/run_scenario.py`. 5 new tests (fake-ULog fixture,
      same stub pattern as `test_px4_adapter.py`), 73 passed/1 skipped,
      ruff clean.
- [x] Automate repeated SITL runs — `scripts/run_sitl_batch.py` (`2153f9e`).
      Launches N headless PX4 SITL instances back to back, archives each
      `.ulg` under a timestamped `datasets/sitl/batch_<id>/` dir with a
      manifest, and optionally (`--run-pipeline`) feeds each straight
      through `run_experiment_from_ulog` for an N-row benchmark summary
      in one command. `make sitl-batch RUNS=5 DURATION=30`. Deliberately
      plumbing-only — idling SITL, no flight-maneuver scripting (that's
      a fault-scenario/flight-profile decision, not D's lane); flown
      batch runs noted in `later-ideas.md` rather than expanded here.
      5 new tests (archiving, manifest, summary.csv, one-run-failure
      doesn't abort the batch), 78 passed/1 skipped, ruff clean. Not yet
      smoke-tested against a real `make px4_sitl` launch in this
      environment (no PX4 build here) — worth a manual run wherever
      PX4-Autopilot is buildable before calling this fully proven.

### Week 4
- [x] Automated final technical report generation — `scripts/generate_report.py`.
      Builds `reports/week4_technical_report.md` from the synthetic-scenario
      benchmark table (`reports/benchmark_latest.csv`): summary counts,
      per-scenario results table, and an explicit "known open risk" section
      calling out the unresolved 17x EKF-vs-PX4 gap so it can't get lost.
      Deliberately excludes the real-PX4-log comparison from the
      customer-facing numbers until N resolves/confirms that gap — see
      Week4 decision gate above. `make report` runs it standalone.
- [x] One-command demo (`make demo` or equivalent) — redefined `make demo`
      to `python scripts/generate_report.py --run-all`: runs every
      registered scenario, rebuilds the benchmark table, and regenerates
      the report + `reports/scenario_comparison.png` in one command.
      (Old single-scenario-plot behavior is still available via
      `make simulate && make plot`.)
- [x] Package the observer for handoff — `docs/handoff.md`: what the
      system is, how the pieces fit together, current Week4 status,
      known limitations, and ownership, all linking out to the
      existing docs rather than duplicating them. Pointed to from
      `README.md`'s new "Handoff" section.
- [x] Customer-facing plots prepared — `reports/scenario_comparison.png`,
      a per-scenario position-RMSE bar chart (red = false alarm raised),
      generated by the same report script.
- [x] Confirm all 4 people can run the full project cold — full suite
      and `make demo` verified green in this environment throughout
      Week4; confirmed 2026-08-25 by all 4 teammates independently
      running the project from a fresh clone.

---

## Person A — AI/ML, fault detection, anomaly evaluation

Owns fault injection and the integrity/trust-state logic. Does not start
with deep learning — rule-based/statistical baseline first, justify ML only
if it beats that baseline.

### Week 1
- [x] Sensor-data exploration (residuals, outliers) on synthetic healthy data — `experiments/week1_sensor_exploration.ipynb`
- [x] Basic threshold detector (throwaway, for learning) — 3-sigma statistical thresholding on accel residuals, ~0.30% false-positive rate documented
- [x] Initial fault labels defined — NOMINAL/SUSPECT labels in notebook, exported for Week 2
- [x] `docs/vision_scope.md` — document where visual info would fail (no VIO build yet). Moved from repo-root `visions_scope.md` to `docs/vision_scope.md`.

### Week 2
- [x] Fault-injection framework (GNSS dropout, timing faults) — `docs/timing_fault_scenarios.md`, merged `579220a`
- [x] Add these as real entries in `src/runner.py`'s `AVAILABLE_SCENARIOS`
- [x] Rule-based fault detector (`src/integrity_monitor.py`) — merged, calibrated after an initial false-alarm-on-healthy-data bug was caught and fixed
- [x] `docs/fault_detection_rules.md` — updated with calibrated thresholds
- [x] Work with Person N on TRUSTED/DEGRADED/UNTRUSTED/LOST transitions — `apply_monitor_state()`, single source of truth for trust state per `ekf.py`'s docstring

### Week 3
- [x] Compare detector output against PX4's own estimator status flags — executed on `run_01.ulg` (27,010 samples @ 250 Hz, 95.15% state agreement with PX4 `estimator_status_flags`, 3.61% nominal false alarm rate concentrated in initial filter convergence transient), artifacts in `reports/week3_aiml_px4_replay_summary.csv` and `docs/week3_report_A.md`.
- [x] Precision / recall / false alarms / misses / detection delay computed — `src/benchmark.py` (`ef5024c`), real columns confirmed in code (`precision`, `recall`, `miss_rate`, alongside D's existing `detected`/`detection_time_s`/`false_alarm`). Synthetic results: dropout/jump/stale-fix/bias-drift all detected (delays 0.2s–7.4s), delay/jitter faults still missed — matches the earlier note that these may need threshold tuning.
- [x] Determine whether simple rules are sufficient — full writeup in `docs/week3_report_A.md` and `reports/week3_aiml_initial_summary.md`. **Conclusion: YES for v0.** Deterministic chi-square gating and stream timeouts reliably catch all primary failure modes, match PX4 status >95%, and align with Person H's hardware coprocessor partition without ML inference overhead. Week 4 will evaluate lightweight statistical accumulation (CUSUM) for sub-threshold timing faults.

### Week 4
- [x] Freeze the detector — `src/integrity_monitor.py` frozen with deterministic NIS thresholds (15.0 DEGRADED, 30.0 UNTRUSTED), stream-health inter-arrival timing checks (8ms jitter / 350ms delay bounds), and startup convergence warmup filtering. Specification documented in `docs/fault_detection_rules.md`. 124 unit tests passing.
- [x] Run on full benchmark suite — re-executed across all scenarios via `python scripts/generate_report.py --run-all` (`make demo`). 100% of injected faults detected (6/6), 0 false alarms on nominal synthetic baseline, detection delays 0.20s–0.82s for timing and step faults. Artifacts in `reports/benchmark_latest.csv` and `reports/week4_technical_report.md`.
- [x] Try one simple statistical/ML model only if clearly justified — evaluated CUSUM (cumulative sum) statistical residual accumulation ($\kappa=4.0$, thresholds $20.0$/$40.0$) alongside stream inter-arrival timing in `src/integrity_monitor.py`. Successfully detects sub-threshold timing jitter and latency faults without elevating false alarm rates.
- [x] Explicit written conclusion: does ML add value in v0? ("No" is a valid, successful answer.) — completed in `docs/week4_ml_determination.md`. **Conclusion: NO for v0.** Deterministic rules + CUSUM statistical accumulation achieve 100% fault detection with 0 false alarms and >95% PX4 agreement, providing full certifiability and direct alignment with Person H's hardware coprocessor partition without heavy ML runtime overhead.

---

## Customer track (team-wide, needs an explicit owner)

**Owner assigned 2026-08-26: D and N, starting outreach 2026-08-27.**
This track has had zero recorded conversations across the whole sprint
— the technical foundation (EKF frozen, EKF3D scoped, H's hardware work
closed out) is otherwise in good shape, so this is now the actual
bottleneck. Update the counts below as conversations happen.

- [ ] Week 1: 2+ conversations
- [ ] Week 2: 4+ additional (running total ~6)
- [ ] Week 3: running total 10–12
- [ ] Week 4: running total 15–20, at least one design-partner candidate or a clear explanation why none exists
