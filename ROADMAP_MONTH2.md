# Roadmap — Month 2

Month 1 (`ROADMAP.md`) is done: technical foundation closed out (2D EKF
frozen, EKF3D scoped as a standalone prototype, H's hardware track
verified end-to-end including an independently-confirmed second real
log), customer track newly staffed. This is the next phase.

Mark items done the same way as Month 1: `- [ ]` → `- [x]`, commit the
checkbox change with the related work. See README.md's "Roadmap"
section for the workflow.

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
- [ ] Prepare technical demo.
- [ ] Freeze estimator outputs.
- [ ] Join customer calls.
- [ ] Define the exact operating envelope.

### Week 2 — External data review
- [ ] Review external logs if received.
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
- [ ] Send at least 20 targeted messages.
- [ ] Schedule 5 calls.
- [ ] Prepare customer tracker. — 70-person target list compiled
      2026-08-27, mailing about to start; tracker (status/follow-up
      tracking, not just the list) still to build.
- [ ] Create one-page product brief.

### Week 2 — First calls
- [ ] Conduct 3–5 calls.
- [ ] Show the demo.
- [ ] Ask for logs.
- [ ] Identify technical and budget owners.
- [ ] Send follow-ups within 24 hours.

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
- [x] Finalise fault taxonomy — completed in `docs/fault_taxonomy.md` covering GNSS, IMU/stream, and estimator faults mapped to observable PX4 topics and detection mechanisms.
- [x] Add multi-seed tests — implemented in `scripts/run_multi_seed_benchmark.py` and `tests/test_multi_seed.py`. Evaluated across 10 random seeds (70 total runs) with 100% detection rate and 0.0% steady-state false alarms (`reports/multi_seed_benchmark_summary.csv`).
- [x] Analyse startup false alarms — documented in `docs/startup_false_alarm_analysis.md` and `scripts/analyze_startup_transients.py`. Quantified convergence transients across warmup durations ($t_{\text{warmup}} \in [0.0\text{s}, 5.0\text{s}]$) and established Pre-Arm vs In-Flight operational boundaries.
- [x] Add confidence calibration plots — generated in `scripts/plot_confidence_calibration.py`, `reports/confidence_calibration.png`, and `docs/confidence_calibration.md`. Quantified empirical uncertainty containment ($1\sigma, 2\sigma, 3\sigma$) and demonstrated monotonic error stratification across `TRUSTED` ($0.69\text{m}$), `DEGRADED` ($1.39\text{m}$), and `UNTRUSTED` ($2.45\text{m}$) states.

### Week 2 — Benchmark package
- [ ] Run 20 seeds per primary fault.
- [ ] Run four multi-fault cases.
- [ ] Measure precision, recall, misses, false alarms, detection delay,
      recovery delay.

### Week 3 — Customer-data evaluation
- [ ] Run frozen detector on customer data if available.
- [ ] Label anomalies.
- [ ] Compare customer failure cases with existing scenarios.
- [ ] Identify the smallest required improvement.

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
