# Roadmap — Month 2

Month 1 (`ROADMAP.md`) is done: technical foundation closed out (2D EKF
frozen, EKF3D scoped as a standalone prototype, H's hardware track
verified end-to-end including an independently-confirmed second real
log), customer track newly staffed. This is the next phase.

Mark items done the same way as Month 1: `- [ ]` → `- [x]`, commit the
checkbox change with the related work. See README.md's "Roadmap"
section for the workflow.

---

## Current status (Person D, 2026-09-01)

One week into Month 2. Read this section first — it's the fast path to
"where do things actually stand," the per-person sections below carry
the full history and verification detail.

**A — Week 3's headline items done, but two things need A's own
follow-up, not more new work.** Seed-61 fix (`warmup_period_s=2.0`,
M-of-N=2 gating) and the 8-real-log batch replay are both merged and
independently verified — 20-seed benchmark reproduced bit-exact
(0.0% false alarm, 100% detection), and the core scope-mismatch
diagnosis (PX4's status flags sweep in magnetometer/vertical-accel
issues our 2D filter never fuses) is real and independently
corroborated straight from the code and raw log data. **Two things
need A's direct attention before Week 3 closes out, not before
starting**:
1. **A number in the diagnosis didn't reproduce and was corrected on merge**: the claim that our detector "closely tracks" PX4's own horizontal-only fault signal (23.2%/18.5%) measured at 11.0%/7.3% independently — real finding, once corrected: our detector still fires 2.3–4.2× more often than PX4's own horizontal-only signal, a real gap, not close agreement. Worth understanding *why*, not just noting the number.
2. **An unexplained design change**: `evaluate_state()`'s priority reordering (timing-check now runs before severe-innovation classification) can downgrade a genuinely severe fault to `DEGRADED` on data where GNSS's native rate exceeds the old fixed delay default. Needs A to confirm whether this was intentional.

Then: Week 3's remaining checklist (label anomalies, compare failure
cases against existing scenarios, identify the smallest required
improvement) is the natural next step, now informed by a *more precise*
number (2.3–4.2×, not just "weak") than a week ago.

**N — Week 1 nearly done, Week 2 done and verified, Week 3 is
genuinely gated on a customer now.** "Join customer calls" remains
Week 1's one open item, gated on D's outreach producing calls. Week 2
(external log review across the 8 real public logs) is merged and
independently verified — every number reproduced exactly on rerun; one
gap found and fixed on merge (a real `data_integrity_pass` FAIL on the
hexarotor log was sitting in the CSV but not called out in the prose).
Unlike Week 2, **Week 3 ("customer-specific report") can't be redirected
to public data the same way** — it's specifically about a customer's
operating envelope and needs an actual customer relationship, so N is
now legitimately waiting on D's outreach track, same as the Week 1 item.

**D — tracker built but not reflected in the checkboxes; real technical
contribution happened alongside outreach.** The Week 1 tracker item was
still unchecked despite `PX4_Outreach_Tracker_1.xlsx` existing as a
real 72-row tracker with segment, evidence-tier, contact, and
status/follow-up columns — corrected below. **Open question, not yet
answered here**: has outreach actually been sent yet? The tracker and
the email template (`docs/outreach_email_template.md`) are both built;
whether messages have gone out is D's own status to fill in, not
something inferred from repo state. This is now the actual bottleneck
for both N's Week 1/3 items and the company's month-end success
criterion — the technical tracks (A, N's Week 2, the ingestion fixes)
are now ahead of the customer pipeline feeding them, not the other way
around.

**H — structurally blocked, not behind on effort. Needs a decision,
not another status check.** Zero Week 1/Week 2 items done, one week+
into Month 2, same blocker as Month 1: no HDL simulator available in
this environment. Repeating "still blocked" every week without a
decision isn't a plan. **This needs an actual decision this week**:
either get H simulator access (their own machine, a cloud EDA tool, a
free/open simulator like Verilator or Icarus if the testbench doesn't
need a commercial one specifically) or explicitly timebox/descope H's
Month 2 RTL output until access exists, so a real month doesn't pass
with nothing to show for a fixable blocker.

---

## Three parallel tracks

1. **Product hardening** — H and A.
2. **Navigation/scientific validation** — N, partly with A.
3. **Customer discovery and commercial validation** — D and N.

## The RTL correction

**H should not jump straight into RTL implementation before the
software interface and verification vectors are frozen.** H can work
on RTL, but it must be a small, verifiable timestamp/stream-health
block — not a chip implementation of the whole product.

The apparent one-cycle lag found in `rtl/tb_timestamp_health_monitor_v0.sv`
(see `ROADMAP.md`'s Person H Week4 section) must be confirmed first. A
real testbench is valuable, but it isn't complete until it runs under
an actual HDL simulator and passes — no HDL simulator has been
available in this environment to do that yet.

---

## Person H — RTL and hardware-boundary implementation

### Build
- `timestamp_health_monitor.sv`, a synthesizable stream-health monitor.
- Input-valid, timestamp, and stream-status interfaces.
- Gap, stale, duplicate, and out-of-order detection.
- `INIT`/`NOMINAL`/`DEGRADED`/`FAULT` state machine.
- Saturating fault counters.
- Configurable thresholds.
- Status and fault-reason outputs.

### Do not build
- Full EKF in RTL.
- Neural-network hardware.
- GNSS receiver.
- FPGA board integration yet.
- Custom chip.
- Anything requiring an unproven customer requirement.

### One-month output
```text
Python reference
→ RTL implementation
→ executable HDL testbench
→ equivalence report
→ synthesis/resource estimate
```

### Week 1 — Freeze interfaces

**Status (Person D, 2026-09-01):** zero items below done, one week+
into Month 2 — see "Current status" at the top of this file. This is
still the same environment blocker from Month 1 (no HDL simulator
available), not a new problem, but it needs an actual decision this
week (simulator access, or an explicit timebox/descope) rather than
carrying forward unchanged again.

- [ ] Fix and run the RTL testbench.
- [ ] Confirm state-machine timing (resolve the suspected one-cycle lag).
- [ ] Define the RTL input/output contract.
- [ ] Generate test vectors from the Python reference.

### Week 2 — Verify against the Python reference
- [ ] Verify RTL against Python test vectors.
- [ ] Run multiple fault sequences.
- [ ] Produce simulation waveforms.
- [ ] Document unsupported conditions.

### Week 3 — Resource/latency estimate
- [ ] Estimate RTL resource usage.
- [ ] Measure simulated latency.
- [ ] Define whether the hardware block has a credible future advantage.
- [ ] Do not claim chip necessity.

### Week 4 — Verification report and decision
- [ ] Deliver RTL verification report.
- [ ] State whether the candidate co-processor block remains justified.
- [ ] Document what must happen before FPGA.

---

## Person N — Outreach plus navigation lead

N should absolutely help with outreach, but should remain the
technical person on customer calls.

### N owns
- Technical demonstrations.
- Explaining the estimator.
- Reviewing customer logs.
- Understanding customer navigation stacks.
- Defining whether the customer's problem is actually relevant.
- Answering PX4/ArduPilot questions.
- Maintaining the 2D estimator scope boundary.
- Deciding when a customer request requires a new estimator milestone.

### N should not spend the month
- Rebuilding the EKF without customer evidence.
- Chasing the extreme manoeuvre again.
- Integrating EKF3D into production immediately.
- Adding sensors speculatively.
- Tuning against one log.

### One-month output
- Five to ten technical customer conversations.
- At least one customer log or failure case.
- A customer-specific data-quality report.
- A clear recommendation for the next estimator milestone.

### Week 1 — Freeze outputs, join calls

**Verification note (Person D, 2026-08-27):** merged from `origin/person_n`
after independently rerunning the code and every registered scenario, the
same standard applied to every teammate submission this sprint. Real and
verified: rotation-fix/SLERP/NIS-gating/timing-match claims in
`docs/estimator_input_output.md`, `state`-field population, 100% detection
across all 6 fault scenarios, 0% false alarm rate, and GNSS-timing
thresholds (8ms jitter / 350ms latency / 1.0s timeout) in
`docs/operating_envelope.md` §4. Three inaccuracies found and corrected in
place, same pattern as A's Week 1 submission: `reason` was claimed
"Resolved" but is a hardcoded empty-string placeholder end to end (no
reason-code logic exists anywhere); `docs/operating_envelope.md` §5 claimed
the monitor emits a `HIGH_DYNAMICS_OUT_OF_ENVELOPE` code and enforces
roll/pitch/rate/velocity limits, none of which are implemented (only GNSS
timing and NIS/CUSUM drive state today) — reframed §§1–3 as analytical,
not-yet-enforced bounds; `docs/demo_guide.md`'s claimed 0.20s–0.82s
detection-latency range excluded `imu_bias_drift_10s`'s real 7.20s
(CUSUM catches slow drift late by design, not a bug, but the range hid
it). Also fixed a real bug in `scripts/customer_demo.py`: its Report Card
read `detected`/`detection_time_s`/`false_alarm`/`duration_s` from a
metrics dict that never contains those keys, so it silently printed
"FAILED (Missed)" and "0.00s" for every fault regardless of actual
(correct) detection — confirmed by running it. Rewrote the Report Card to
derive these from the real state-transition data; also fixed a
`UnicodeEncodeError` crash on the default Windows console encoding
(reproduced here). Full suite: 161 passed/1 skipped after merge.

- [x] Prepare technical demo — `scripts/customer_demo.py`, `docs/demo_guide.md`. Interactive + `--scenario` CLI replay of any registered scenario with live telemetry and a Report Card summary. Report Card and Windows console crash fixed during integration (see note above).
- [x] Freeze estimator outputs — `docs/estimator_input_output.md` updated to "frozen v0" status. `state` field genuinely resolved (verified live); `reason` field is not — corrected in place, tracked as follow-up work.
- [ ] Join customer calls.
- [x] Define the exact operating envelope — `docs/operating_envelope.md`. GNSS-timing bounds (§4) are real, active thresholds. Attitude/rate/velocity bounds (§§1–3) are analytically reasoned but not currently enforced by any code — corrected from "resolved" framing to "recommended, not yet enforced."

### Week 2 — External data review

**Reframed (Person D, 2026-09-01):** this no longer needs to wait on a
customer log. 8 real public PX4 logs are already pulled, vetted for
schema/topic compatibility, and sitting in `datasets/real/px4_public/`
(see A's Week 3 section for the ingestion-bug history and current
detection-quality findings on them). N's lens on the same data is
different from A's: not "does the detector call faults correctly" but
"is this data itself trustworthy and in-scope" — frame conventions,
units, timestamp sanity, sensor provenance, whether each log's flight
profile is even a fair test of the 2D estimator's operating envelope.

- [ ] Review external logs if received. — **can start now**: review the 8 real public logs in `datasets/real/px4_public/`, not gated on a customer log arriving first.
- [ ] Check frame, units, timestamps, and data provenance.
- [ ] Do not tune until data is understood.

### Week 3 — Customer-specific report
- [ ] Produce a customer-specific technical report.
- [ ] State whether the current v0 supports the customer's operating envelope.
- [ ] Recommend one estimator improvement, only if necessary.

### Week 4 — Freeze scope, next milestone
- [ ] Freeze v0 estimator scope.
- [ ] State whether EKF3D is now justified.
- [ ] Define the next measurable technical target.

---

## Person D — CEO and outreach owner

### D owns
- Prospect list.
- Outreach volume.
- Scheduling.
- Follow-ups.
- CRM.
- Demo coordination.
- Customer notes.
- Grant pipeline.
- Investor pipeline.
- Final month-end decision document.

### Weekly target
- 20–30 targeted messages.
- 5–8 follow-ups.
- 3–5 completed technical calls.
- 1–2 demo sessions.
- One written customer insight report.

Do not optimise for messages sent. Optimise for: logs received,
platform access, defined problem statements, pilot commitments,
introductions to technical decision-makers.

### Week 1 — Start outreach
- [ ] Send at least 20 targeted messages. — **status unconfirmed**: template ready (`docs/outreach_email_template.md`), tracker ready, actual sends not verified here — D to update.
- [ ] Schedule 5 calls. — depends on the above.
- [x] Prepare customer tracker. — `PX4_Outreach_Tracker_1.xlsx`: 72 organizations across 6 segments, split N(1-25)/D(26-50)/A(51-61)/H(62-72), with `Evidence`/`Contact`/`Status`/`How Contacted`/`Contact Date`/`Follow-up Date` columns — real status/follow-up tracking, not just a list. Uniform outreach template built alongside it (`docs/outreach_email_template.md`, tiered by PX4/ArduPilot evidence confidence).
- [ ] Create one-page product brief. — still open; no deck/brief exists in `docs/` yet.

### Week 2 — First calls
- [ ] Conduct 3–5 calls.
- [ ] Show the demo.
- [ ] Ask for logs.
- [ ] Identify technical and budget owners.
- [ ] Send follow-ups within 24 hours.

**Data-pipeline work alongside outreach (2026-08-31):** pulled and
vetted 5 real public PX4 logs to unblock the real-log path ahead of
customer data — found and fixed two ingestion bugs in the process, and
surfaced a real threshold-calibration gap. Full detail under Person
A's Week 3 section below (customer-data evaluation is A's lane; this
was independent public data, not a customer log).

### Week 3 — Customer-specific evaluation
- [ ] Conduct demos.
- [ ] Draft design-partner agreement.
- [ ] Define pilot scope.
- [ ] Determine whether the customer will provide logs, simulator access,
      flight data, platform access, or paid engineering work.

### Week 4 — Decision
- [ ] Complete 15–25 customer conversations.
- [ ] Secure one design-partner candidate or explain why not.
- [ ] Prepare grant/investor evidence.
- [ ] Lead the continue/narrow/pivot/stop meeting.

### D's target list
Start with: PX4/ArduPilot drone OEMs, drone inspection companies,
surveying and mapping companies, defence-UAV companies, robotics
companies, university drone labs.

### D's role on calls
D asks: who experiences the problem? How often? What is the
consequence? Who owns the budget? What would a pilot look like? What
is the next action?

---

## Person A — product validation and integrity-monitor improvement

A should not be left without a clear role. A's best next assignment:

> **Own the integrity-monitor product layer and build the evaluation
> system that proves whether the output is useful.** This is more
> important than adding AI.

### 1. Improve the fault model

The current detector works on registered scenarios, but real customer
failures will not arrive with labels. Build a more systematic fault
taxonomy, then determine which of these are observable from available
PX4 topics.

GNSS faults: complete dropout, stale fix, position jump, velocity
jump, slowly drifting position, sudden accuracy degradation,
inconsistent position/velocity, fix-type downgrade, satellite-count
collapse.

IMU/stream faults: missing samples, duplicate timestamps, out-of-order
samples, timestamp jumps, sample-rate changes, bias drift, saturation,
constant-value sensor, noise increase.

Estimator faults: covariance collapse, innovation growth, innovation
oscillation, state discontinuity, uncertainty under-reporting, recovery
too quickly after a fault.

### 2. Build confidence calibration

Don't stop at four labels. For every time step, produce:
```text
trust_state
reason_codes
position_uncertainty
velocity_uncertainty
sensor_health
time_since_last_valid_measurement
```
Then compare estimated uncertainty with actual error: when `TRUSTED`,
how often is actual error below the defined limit? Does `DEGRADED`
correlate with increased error? Is `UNTRUSTED` materially worse? Does
the state transition happen before the error becomes operationally
dangerous? Produce reliability diagrams or calibration plots if the
data supports them.

### 3. Analyse false alarms

The reported 3.61% nominal false alarm rate during convergence
(`docs/week3_report_A.md`, `docs/fault_decision_gate_rollup.md`) needs
careful treatment. Produce separate results for: full log including
startup, warm-up period excluded, steady-state healthy operation,
different warm-up durations, different initial conditions. **Do not
simply remove the startup period because it improves the result** —
explain why the startup period is operationally different and whether
the customer would see it.

### 4. Test multi-fault scenarios

The current 6/6 result uses individual faults. Real failures may
overlap. Add only a small number of combinations: GNSS dropout + IMU
bias, GNSS jump + timing delay, GNSS stale fix + sensor gap, GNSS noise
increase + high manoeuvre. Do not claim complete coverage — the goal is
to learn whether the state machine behaves sensibly when faults
overlap.

### 5. Build the "why not PX4?" evidence

Work with D and N to create a precise comparison:

| Capability | Simple threshold | PX4 status | Your observer |
|---|---|---|---|
| GNSS dropout detection | | | |
| GNSS jump detection | | | |
| Timing-gap detection | | | |
| Sub-threshold accumulation | | | |
| Reason code | | | |
| Detection rate | | | |
| Output rate | | | |
| Independent observer | No | No | Yes |

Do not say the system is better merely because it runs at 250 Hz —
higher frequency is useful only if it detects or reports something
meaningfully earlier (see `docs/px4_status_differentiation.md`, which
already makes this argument correctly for the existing comparison).

### Week 1 — Fault taxonomy and calibration setup

**Verification note (Person D, 2026-08-27):** merged from `origin/person_a`
after independently re-running every script (not just reading the
diff) — the same standard applied to every teammate submission this
sprint. Two of the four deliverables below had real, materially
inaccurate numbers that didn't match their own scripts' output and
have been corrected in place (see the integration notes in
`docs/startup_false_alarm_analysis.md` and `docs/confidence_calibration.md`).
Fixed a pandas `FutureWarning` in `run_multi_seed_benchmark.py` in the
process. Full suite: 161 passed/1 skipped after merge.

- [x] Finalise fault taxonomy — `docs/fault_taxonomy.md`, GNSS/IMU/stream/estimator faults mapped to observable PX4 topics and detection mechanisms. Three "Shipped (v0)" claims (clock-reset re-init, state-discontinuity bound check, fault-clearance hysteresis) didn't match `src/integrity_monitor.py`/`src/ekf.py` and were downgraded to Planned/Partial — see the doc's integration note.
- [x] Add multi-seed tests — `scripts/run_multi_seed_benchmark.py` + `tests/test_multi_seed.py`, 10 seeds × 7 scenarios (70 runs), reproduced exactly. 100% detection rate and 0.0% false-alarm-rate-across-seeds hold up. **Not surfaced in the summary docs, worth a look in Week 2's deeper pass**: `gnss_jump_5m` has 23.6% mean precision and `gnss_timing_jitter_10ms` has 32.8% mean recall in the same CSV (`reports/multi_seed_benchmark_summary.csv`) — "100% detection" is a looser metric than precision/recall, and these two are weak on the latter.
- [x] Analyse startup false alarms — `docs/startup_false_alarm_analysis.md`. **Original §3 table was not reproducible** — its warmup-duration-vs-false-alarm-rate decay (3.61%→1.84%→0.42%→0%) doesn't match any script output; only the 0.0s/3.61% point (the real Week3 log measurement) was real. Rewritten to present the one real measurement and the actual (flat 0.00%) synthetic sweep separately, with the discrepancy documented rather than hidden.
- [x] Add confidence calibration plots — `scripts/plot_confidence_calibration.py`, `reports/confidence_calibration.png`, `docs/confidence_calibration.md`. Mean error stratification across `TRUSTED`/`DEGRADED`/`UNTRUSTED` ($0.69$/$1.39$/$2.45$m) is real and reproduced exactly. **The "Nominal" calibration column and "Max Position Error" column were not** — independently computed the real numbers (nominal 1σ/2σ/3σ containment 31.4%/84.3%/99.3%, not the claimed 69.4%/96.8%/99.9%) and rewrote §3/§4 accordingly. Real finding, once corrected: calibration under-contains at 1σ in *both* nominal and fault conditions, not just under fault — flagged as an open item, not a solved story.

### Week 2 — Benchmark package

**Verification note (Person D, 2026-08-28):** merged from `origin/person_a`
after the same independent-rerun standard as every submission this sprint
— isolated worktree, reran `scripts/run_multi_seed_benchmark.py --num-seeds 20`
from scratch and diffed against the committed CSVs. Genuinely clean this
time: every number in `docs/Month2_week2_report_A.md` (detection delays,
precision/recall, recovery delays, RMSE, across all 11 scenarios)
reproduced bit-exact (floating-point-epsilon only). No fabrication, no
false "Resolved" claims. Full suite: 166 passed/1 skipped.

One real signal sitting in the raw data but not mentioned in the report,
worth carrying into Week 3: `false_alarm_rate_across_seeds` is **5%
(1/20), uniformly, across 10 of the 11 scenarios** — not 0% as the
executive summary's framing implies. Traced it to seed 61 specifically:
that seed's pre-fault convergence transient (before t=15s, same base
noise draw shared across scenarios) briefly trips a non-`TRUSTED` state
in every scenario that reuses it (`mf_noise_and_maneuver`, on the
different `turning_motion` trajectory, hits it via seed 45 instead — same
mechanism, different seed). This directly connects to A's own Week 1
`docs/startup_false_alarm_analysis.md` (warmup-period false alarms) but
tests a different axis — seed variability rather than warmup-duration
sweep — and wasn't covered there. Not a bug, not fabricated, just an
unmentioned real finding: a 1-in-20-seed chance of a false alarm during
the pre-fault convergence window is worth a line in the report and a
Week 3 look at whether it's reproducible/explicable at the trajectory
level. (Also fixed a stale filename reference below: the report is
`docs/Month2_week2_report_A.md`, not `docs/week2_report_A.md`.)

**Diagnosis (Person N, PR #13, merged 2026-08-29):** root-caused the 5%
finding above in `docs/seed_61_analysis.md`. Independently reran
`healthy` under seed 61 and confirmed exactly two anomalous ticks —
`innovation_norm` 16.05 at t=0.2s (startup convergence transient) and
16.68 at t=45.0s (an isolated chi-square tail event) — both bit-exact
against a fresh rerun here. The math checks out too: NIS follows
$\chi^2_2$, so $P(\text{NIS}\ge15) = e^{-7.5} \approx 0.055\%$ per
update, giving a real per-run chance of a spurious crossing (verified:
0.055%/update, 15.2%/300-update run, ~3.3 expected over the full
6,000-update benchmark — not a bug, expected statistical behavior of a
single-tick threshold). Two concrete fixes proposed for A to pick up in
Week 3: (1) a `warmup_period_s` on `apply_monitor_state()` to suppress
the t=0.2s convergence-transient class specifically, and (2) an M-of-N
consecutive-violation requirement before transitioning state, which
drops the false-alarm probability to ~3×10⁻⁷ while keeping sub-second
latency on real persistent faults. Neither is implemented yet — this
PR is diagnosis only, no code changes to `src/integrity_monitor.py`.

- [x] Run 20 seeds per primary fault — executed across all 7 baseline scenarios (140 runs), 100% detection rate confirmed, precision/recall/delay distributions saved to `reports/week2_multi_seed_20_summary.csv`.
- [x] Run four multi-fault cases — added and evaluated `mf_dropout_and_imu_drift` (MF-01), `mf_jump_and_delay` (MF-02), `mf_stale_and_gap` (MF-03), and `mf_noise_and_maneuver` (MF-04) in `src/simulator.py`, `src/runner.py`, and `tests/test_multi_fault_scenarios.py`.
- [x] Measure precision, recall, misses, false alarms, detection delay, recovery delay — full 220-run benchmark package completed across 11 scenarios with comprehensive analysis documented in `docs/Month2_week2_report_A.md` and `reports/week2_multi_seed_20_summary.csv`. See verification note above re: the unmentioned 5% pre-onset false-alarm rate.

### Week 3 — Customer-data evaluation

**Pre-Week 3 note (Person D, 2026-08-31):** while customer logs are
still pending, pulled 5 real public PX4 logs from `logs.px4.io`
(CC-BY 4.0 — searched and filtered from the full 455K-log public
database, not hand-picked from a small sample) to sanity-check the
real-log ingestion path independently, ahead of needing it for actual
customer data. Files in `datasets/real/px4_public/` (gitignored, same
as all `.ulg` per repo convention).

**Two real ingestion bugs found and fixed** (`bd1bd15`, full detail in
the commit message): `src/px4_adapter.py::load_gnss_samples` only
handled the newer PX4 GNSS schema (`latitude_deg`/`longitude_deg`) and
`KeyError`'d on the legacy `lat`/`lon` int32 schema that 4 of 5 real
logs (including one from 2025-09) actually use — fixed, now handles
both. Worse: `src/px4_conversion.py`'s attitude-quaternion bracket
match used a fixed 20ms tolerance tuned for ~4ms SITL-typical
`vehicle_attitude` spacing; real hardware commonly publishes at only
~20-31Hz (32-50ms spacing), making the two-sided match mathematically
unsatisfiable for gaps > 40ms — **silently dropped 99.9%+ of IMU
samples with no error**, collapsing two logs to 6-9 usable rows out of
tens of thousands. Fixed to derive the tolerance from the log's own
measured attitude spacing instead of a fixed constant.
`run_01.ulg`-class SITL sources are unaffected (already at ~4ms
native spacing, under the fixed floor) — `docs/px4_comparison.md`'s
SLERP conclusion, explicitly scoped to "the ~4ms native attitude rate
/ 20ms tolerance used here," still stands.

**The finding, and its resolution (Person D + A, 2026-08-31):** once
both ingestion bugs were fixed and all 5 logs ran end-to-end with
proportional row counts, the 2 real "healthy" flights (real hardware,
PX4-rated `good`/`great`, 0 logged errors/warnings) showed the detector
flagging **99.7% and 99.9% of all rows `DEGRADED`**.

Initial hypothesis (recorded here, then disproven — leaving both steps
visible rather than only the final answer) was that the NIS thresholds
(15.0/30.0) were tuned against synthetic noise and didn't hold up
against real sensor noise. **That was wrong.** Measured NIS at the
actual real GNSS-update rows was genuinely healthy — mean 0.13-0.16,
well *under* the ~2.0 expected for a healthy chi-square-2 statistic,
not inflated. The position/velocity fault-detection math was fine the
whole time.

**Root cause was the GNSS timing-health check**, not NIS:
`TIMING_JITTER_THRESHOLD_S` (8ms) and `TIMING_DELAY_THRESHOLD_S`
(350ms) both assumed the synthetic simulator's exact, jitter-free 5Hz
GNSS period. Real receivers don't behave that way — one of the two
logs' GPS alternates cleanly between ~400ms/600ms inter-arrival gaps
(~1.8Hz nominal, not the assumed 5-10Hz), with 99.75%/99.92% of real
packets failing the fixed thresholds on both logs. Since
`is_timing_valid` propagates to every IMU-rate row until the next GNSS
update, that alone drove DEGRADED across nearly the whole flight.

**Fixed**: `src/integrity_monitor.py::_resolve_timing_thresholds` now
derives both thresholds from each GNSS stream's own measured median
jitter and nominal inter-arrival gap (same "measured, not assumed"
pattern as the earlier `_resolve_attitude_match_tolerance_ns` fix),
falling back to the fixed defaults on small streams. Result: the two
healthy flights dropped from 99.7%/99.9% DEGRADED to **0.29%/0.06%** —
resolved, not just reduced. The two logs with actual described
GPS-fault events now show proportionate fault activity (25-49%
non-TRUSTED) instead of blanket 85-99% UNTRUSTED. Verified no
regression: all 11 synthetic scenarios, including the deliberate
`gnss_timing_jitter_10ms` fault this exact code path is meant to catch,
detect at identical latency to before. Full suite: 171 passed/1
skipped.

**Still open, not addressed here**: on the real log with an actual
pilot-reported GPS fault, agreement with PX4's own status flags is
67.8% (13.8% precision / 25.2% recall) — confirmed unchanged after this
fix (that log's GPS timing was already within the old fixed thresholds
most of the time, and its dense ~202Hz `vehicle_attitude` stream was
never affected by the earlier attitude-tolerance fix either — its
weaker-than-synthetic numbers are a genuine, real detection-quality
gap, not a timing-check or ingestion artifact). Worth comparing against
synthetic benchmark precision/recall once Week 3 actually runs the
checklist below. The 5% synthetic-seed false-alarm finding from Week 2
(seed 61/45, PR #13) is a separate, smaller, already-diagnosed issue —
not the same mechanism as this one.

**Second validation round (Person D, 2026-09-01):** pulled 3 more real
public PX4 logs, deliberately chosen to stress the fix's edges rather
than repeat easy cases: a non-Quadrotor airframe (Hexarotor,
untested until now), a real log with a different fault type ("multiple
EKF failures," not GPS), and a second healthy control on older
hardware (PX4_FMU_V3). 2 of 3 ran cleanly; the third failed for a
legitimate, pre-existing reason, not a new bug:

- **Hexarotor (CUAV X7 Pro)**: `run_experiment_from_ulog` correctly
  refused to score it — PX4's own `vehicle_local_position.xy_valid` is
  `False` for all 3270 rows of the entire flight, despite the log
  having a real 3D GPS fix (3182 GPS samples, `fix_type` up to 3). This
  is the existing `reference_require_valid` safety guard working as
  designed (see its docstring), not a pipeline defect — this specific
  flight's own PX4 estimator never validated its position, for reasons
  intrinsic to that flight/rig, so there's no usable ground truth to
  score against. First real confirmation that guard fires correctly
  outside its own test suite.
- **QAV250, "multiple EKF failures"**: ran cleanly, 30.3% `DEGRADED` —
  proportionate to the pilot's own note, not a blanket wall. Agreement
  with PX4's own status: 62.9% (11.9% precision / 26.6% recall). This
  is now a **third** independent real log landing in the
  same 60-68% agreement / 12-26% precision-recall band as the FDNY log
  (67.8% / 13.8% / 25.2%) — real-world detection precision/recall
  being substantially weaker than synthetic benchmarks is looking like
  a consistent pattern, not one unlucky log. Strengthens the case for
  addressing it in Week 3, not a one-off.
- **PX4_FMU_V3 healthy control**: 95.5% `TRUSTED`, 4.5% `DEGRADED` —
  diagnosed, not left as a loose end: measured median GPS jitter here
  is genuinely tiny (1.9ms, keeping the adaptive threshold at the fixed
  8ms floor, not loosened), but a real minority of gaps (~17%) reach up
  to 2 seconds at p99 — a real, if minor, GPS irregularity that PX4's
  own status doesn't flag (`reference_positive=0`) but our monitor
  does. Read as the fix correctly discriminating a genuine minority
  anomaly from the majority's normal behavior, not a residual bug -
  the fix isn't just "loosen everything," it stays tight when a
  receiver's actual normal jitter is tight.

- [x] Run frozen detector on customer data if available. — **done (Person A, 2026-09-01)**: replayed all 8 real public logs in `datasets/real/px4_public/` via `scripts/run_real_public_batch.py`, output saved to `reports/real_public_logs_summary.csv`.
- [ ] Label anomalies.
- [ ] Compare customer failure cases with existing scenarios.
- [ ] Identify the smallest required improvement.
- [x] **New, concrete (Person D, 2026-09-01)**: implement `warmup_period_s` and M-of-N consecutive-violation gating per `docs/seed_61_analysis.md`'s already-completed diagnosis — **done (Person A, 2026-09-01)**: implemented in `src/integrity_monitor.py` (`warmup_period_s=2.0`, $M=2$). Reran 20-seed benchmark (220 runs across 11 scenarios): false alarm rate dropped from 5% to **0.0%** across the entire suite (`reports/week3_multi_seed_benchmark_summary.csv`).
- [x] **New, concrete**: investigate the real-world precision/recall gap — **done (Person A, 2026-09-01), corrected on merge (Person D, 2026-09-01):** reviewed the same way as every submission this sprint — checked out the branch, independently reran both `scripts/run_multi_seed_benchmark.py --num-seeds 20` and `scripts/run_real_public_batch.py` against the 8 real logs. Most of this holds up well: the 20-seed benchmark's 0.0% false-alarm / 100%-detection claim reproduced bit-exact against the committed CSV, all 173 tests pass, and the **core diagnosis is real and independently corroborated** — `src/px4_adapter.py::_derive_px4_estimator_state` does flag PX4's reference state as faulty on *any* `reject_*`/`fs_*` field, sweeping in magnetometer/vertical-accel issues our 2D horizontal filter never fuses (confirmed directly against raw ULog data: `reject_mag_y` fires on 82.5% of `healthy_baseline_fmuv6x`'s PX4 status samples). The two healthy logs' reported 97.1%/95.5% raw agreement also reproduced exactly from the committed CSV.

  **One number didn't reproduce and needed correction**: the claim that our detector "closely tracks" PX4's own horizontal-only dead-reckoning signal (25.3% vs claimed 23.2% on FDNY, 30.7% vs claimed 18.5% on QAV250) — independently computing the time-weighted `cs_inertial_dead_reckoning` fraction (and the broader horizontal-only critical-flag set) gives **11.0% on FDNY and 7.3% on QAV250**, not 23.2%/18.5%, under every reasonable methodology tried. The real, more nuanced picture: even scored against PX4's own horizontal-only signal, our detector still fires 2.3–4.2× more often (25.3% vs 11.0%; 30.7% vs 7.3%) — a real gap, not a close match. Doesn't invalidate the core scope-mismatch diagnosis (still correct and well-supported), but the "detector performance is basically sound" framing overstated how tightly it tracks PX4 even on the in-scope signal — worth treating that residual gap as still open, not resolved.

  **One unexplained design change, not yet understood**: `evaluate_state()`'s priority order changed — timing-stream-fault checking now runs *before* both warmup suppression and severe-innovation (`>=30`) classification, not after. Confirmed via a direct repro: on data where the GNSS nominal rate itself exceeds the fixed 350ms delay default (common on several of the real logs, e.g. ~570ms native rate), a severe fault that would previously classify `UNTRUSTED` can now be downgraded to `DEGRADED` purely because timing-check fires first — the pre-existing warmup test needed `enable_timing_check=False` added to keep passing, which is what surfaced this. May well be intentional (arguably defensible: if timing is bad, maybe the innovation reading shouldn't be trusted to grade severity either) but wasn't mentioned in the submission and needs an explicit decision, not a silent side effect — flagging for A to confirm intent before this ships further.

### Week 4 — Freeze and report
- [ ] Freeze the integrity-monitor report.
- [ ] State whether ML is needed.
- [ ] State which faults remain undetected.
- [ ] Define the next evaluation dataset.

---

## Company output by week

- **Week 1**: RTL testbench either passing or explicitly blocked; fault
  taxonomy; calibration report; five customer conversations scheduled;
  customer-facing v0 demo.
- **Week 2**: reproducible benchmark package; first customer feedback;
  at least one external data discussion.
- **Week 3**:
  ```text
  Customer problem
  → available data
  → benchmark
  → gap
  → proposed pilot
  ```
- **Week 4**: RTL verification report, frozen integrity-monitor report,
  frozen v0 estimator scope, 15–25 customer conversations, one
  design-partner candidate (or a clear explanation why not), and the
  continue/narrow/pivot/stop meeting.

---

## Outreach roles on calls

**N explains**: what the estimator sees, what the monitor detects,
what it does not detect, why the 2D limitation exists, what data is
needed.

**D asks**: who experiences the problem? How often? What is the
consequence? Who owns the budget? What would a pilot look like? What
is the next action?

**H joins only when** the customer asks about: data rates, embedded
deployment, hardware interfaces, future co-processor architecture,
timing and determinism.

**A joins when discussing**: fault modes, false alarms, confidence,
anomaly detection, data labelling, why ML is not currently required.

---

## What to improve, product-wise

### 1. Make the output useful

Don't only output `DEGRADED`. Output something like:
```text
State: DEGRADED
Primary reason: GNSS position residual high
Secondary reason: GNSS stream delay increasing
Position uncertainty: 18.4 m
Time since trusted fix: 4.2 s
Recommended operator response: investigate navigation
```
Keep the recommendation advisory and non-control-related.

### 2. Add provenance

Every alert should include: timestamp, sensor source, detection rule,
threshold or statistic exceeded, input data quality, previous state,
new state.

### 3. Test beyond one log

The current real-log evidence is too concentrated. Need: multiple
logs, multiple motion profiles, multiple initial conditions, at least
one independent dataset, separate tuning and test data. **The second
independent log remains important** — Month 1 closed this for the
timing-monitor thresholds specifically (see `ROADMAP.md`'s Person H
Week4 section and `docs/second_log_validation.md`), but do not call the
*whole project* broadly validated on that basis alone.

### 4. Define the customer's decision

Ask what the customer would do with the output: warn the operator,
abort a mapping mission, switch to a safe operating mode, mark a log
as unreliable, trigger a human inspection, qualify a navigation stack,
compare sensor packages, support test reports. If nobody can answer
this, the output is technically interesting but not yet a product.

---

## Final allocation

| Person | Main focus | Secondary focus |
|---|---|---|
| H | RTL timestamp/stream-health block | Hardware boundary and verification |
| N | Technical demos and customer-log analysis | Estimator scope and algorithm ownership |
| D | Customer outreach and company operations | Data pipeline and pilot coordination |
| A | Integrity-monitor hardening and evaluation | Fault taxonomy and confidence calibration |

The correct product-development improvement is not adding more
modules. It is making the existing observer better measured, more
explainable, more reproducible, more useful to an external engineer,
tested on independent data, and clear about its limitations.

## Month-end success criterion

> **One external team reviews the system, provides a real log or
> failure case, and agrees to a defined evaluation.**

If that happens, continue toward a customer-specific pilot and only
then decide whether EKF3D, FPGA, or a chip is the next priority.
