# Remaining Hardware Decisions — Please Confirm

We have already frozen the main Week 4 architecture:

- **Hardware block:** Timestamp & Stream-Health Monitor
- **Input boundary:** PX4 **uORB**, not MAVLink
- **Primary v0 streams:** `sensor_combined.timestamp` and `vehicle_gps_position.timestamp`
- **Primary timing field:** `timestamp`
- **Secondary field:** `timestamp_sample`
- **Scope:** timing/stream health only
- **Thresholds:** 8 ms IMU gap, 64 ms GNSS gap, 96 ms GNSS stale
- **Outputs:** event flags + aggregate state + counters
- **States:** `INIT / NOMINAL / DEGRADED / FAULT`
- **Buffering:** O(1), no FIFO
- **Counters:** 32-bit
- **System response:** hardware reports only; software decides the response

## 1. Second-log threshold validation

We currently have one real PX4/SITL log validating:

- IMU gap = 8 ms
- GNSS gap = 64 ms
- GNSS stale = 96 ms

**Question:** Can we treat these as the v0 thresholds for the hardware specification, with a second independent PX4 log required before final RTL requirement freeze? Or should we collect the second log before even calling them v0?

## 2. `timestamp_sample`

We have decided that `timestamp` is primary and `timestamp_sample` is a secondary/future latency signal.

**Question:** For the current hardware interface, should `timestamp_sample` actually be carried as an input/register now, even though no fault logic uses it yet, or should we leave it entirely out of v0 hardware and add it later?

## 3. `vehicle_attitude.timestamp`

A duplicate-timestamp issue was observed on `vehicle_attitude`.

**Question:** Should attitude timestamp monitoring be:

- **v0.1:** included in the hardware interface/specification but not yet verified, or
- **Future:** completely excluded from the current interface until we implement and test it?

## 4. Physical uORB → hardware boundary

We've selected **uORB logically**, but haven't specified how uORB data physically reaches the hardware block.

**Question:** Should this remain intentionally abstract for now, or should we define a provisional software/bridge interface so the hardware boundary is concrete enough for RTL?

## 5. Register map

We currently have a conceptual memory-mapped register map.

**Question:** Is the conceptual register map sufficient for this phase, or should we freeze the exact register addresses/widths now?

## 6. Hardware platform

MCU vs FPGA has deliberately been deferred.

**Question:** Can we leave both the target platform and hardware clock frequency completely TBD until the companion-computer/deployment decision is made?

## 7. Physical bus/protocol

AXI/APB/SPI/etc. has not been selected.

**Question:** Should the bus/protocol remain TBD and be chosen only after the target MCU/FPGA is selected?

## 8. Final v0 boundary

Please confirm that the intended boundary remains:

```text
PX4 uORB
   ↓
Timestamp & Stream-Health Monitor
   ↓
flags + health state + counters
   ↓
PX4 software
   ↓
optional MAVLink/GCS reporting
```

and that **EKF/NIS/CUSUM logic, sensor modification, actuator control, and mission-level failsafe decisions remain outside this hardware block.**

## 9. Anything else that must be frozen before RTL?

Please identify any additional parameter, interface signal, behavioural rule, or architectural decision that you believe must be settled **before SystemVerilog/RTL starts**.

### Requested response format

Please answer each item as:

`Freeze / Defer / Need more evidence`

with a one-line reason.

---

## Person D's recommended responses (2026-08-26)

**These are D's (integration lane) recommendations, not a team sign-off — H, N, and A
should still weigh in before treating any of this as final.** Reasoning draws on the
Week 4 state of the rest of the project (see `docs/px4_comparison.md` and the
Week 4 decision-gate discussion): the technical work this sprint is solid, but the
customer/deployment track has zero recorded conversations across the whole month, so
nothing platform-dependent should be forced early just because it's the next item on a list.

1. **Second-log validation** — `Freeze (v0 label) / Need more evidence (RTL-final)`.
   One real log is enough to call 8/64/96 ms the v0 thresholds — they're derived from
   measurement, not guessed — but not enough to hard-freeze as final RTL constants.
   This matches what the spec itself already says (§4.4/§15); don't block calling it
   "v0" on collecting a second log, but don't skip the second log before RTL either.

2. **`timestamp_sample`** — `Freeze (carry it, unused)`.
   The register-map concept in `docs/timestamp_stream_health_monitor_spec.md` §17
   already lists `IMU_TIMESTAMP_SAMPLE`/`GNSS_TIMESTAMP_SAMPLE` as read-only registers.
   Carrying the field costs little now and avoids adding a new signal to the interface
   later; no fault logic needs to consume it yet.

3. **`vehicle_attitude.timestamp`** — `Defer`.
   Leave it out of the interface entirely for v0, not even as an unverified v0.1
   surface. It has zero test coverage and zero replay evidence (unlike IMU/GNSS,
   which have both) — adding an unverified signal into a spec you're about to freeze
   undercuts the freeze. Bring it in once it has its own golden-model tests.

4. **Physical uORB → hardware bridge** — `Defer`.
   Stay abstract. A concrete bridge interface is gated on the platform choice (item 6),
   which isn't made — defining register-level physical transport now would be
   guessing ahead of that decision.

5. **Register map** — `Need more evidence` (defer exact freeze).
   The conceptual map is sufficient for the behavioural spec as it stands. Exact
   addresses/widths depend on the bus/protocol and platform (items 6-7), neither of
   which is decided yet.

6. **Platform (MCU vs FPGA) + clock** — `Defer`.
   Correctly gated on the companion-computer decision, which is itself gated on
   customer/deployment signal the project doesn't have yet. No reason to force this
   now.

7. **Bus/protocol** — `Defer`.
   Sequenced after the platform choice (6) — same reasoning, don't decide out of
   order.

8. **Final v0 boundary** — `Freeze`.
   Confirmed. The diagram and out-of-scope list (EKF, NIS/CUSUM, sensor modification,
   actuator control, mission-level failsafe) match what actually got built elsewhere
   this sprint — A's frozen detector + CUSUM and N's EKF/EKF3D both live entirely
   outside this block. Nothing in the rest of Week 4's work conflicts with this
   boundary.

9. **Additional items before RTL** — three concrete gaps, not covered above:
   - **The actual code still isn't in the repo.** `timestamp_health_monitor.py`,
     its test file, and the sample CSVs have never been pushed — only spec/report
     text. Unlike Person A's branch (merged, independently rerun, two real bugs
     caught in the process), the "13/13 passing" and replay numbers here are
     H's own reported results, never independently reproduced. RTL shouldn't start
     against a golden model nobody outside H has actually run.
   - **`timestamp_sample` field placement is still unconfirmed.** §6 of the
     constraints doc itself flags that its exact availability/placement per PX4
     topic needs confirming from the real message/CSV field list before hardware
     implementation — that's a concrete pre-RTL action item, not a decision.
   - **The integration-contract question (§12) is still open**: timestamp-only vs.
     measured-Δt vs. both, as seen by the shared estimator side. Worth closing
     before RTL locks the output interface shape.

   (`vehicle_gps_position` vs `sensor_gps` was the fourth gap as of the original
   Week3 flag — **resolved 2026-08-26**: `vehicle_gps_position` is canonical
   project-wide, matching what this monitor's v0 already used. See
   `docs/px4_topic_mapping.md` §4.)
