# Handoff

Start-here doc for anyone picking up `nav-integrity` who wasn't on the
original 4-person team. Written at the end of the Week 4 sprint
(2026-08-25). Everything here links out rather than repeats — this is
a map, not the territory.

## What this is

A software-only navigation-integrity observer for PX4/ArduPilot: an
EKF that estimates position/velocity from IMU+GNSS, a rule-based
integrity monitor that classifies trust state
(TRUSTED/DEGRADED/UNTRUSTED/LOST) from fault detection, and a
benchmark/report pipeline comparing both against synthetic fault
scenarios and real PX4 SITL logs. See `README.md`'s Scope Freeze
section for what's explicitly in and out of scope.

## Get it running (5 minutes)

```bash
pip install -e ".[dev]" --break-system-packages   # or: make install
pytest -v                                          # or: make test
make demo                                          # runs every scenario, generates the report + plots
```

`make demo` produces `reports/week4_technical_report.md` and
`reports/scenario_comparison.png` — the fastest way to see the system
actually working end to end. Confirmed working from a fresh clone by
all 4 original teammates (2026-08-25).

To replay a real PX4 SITL `.ulg` log instead of a synthetic scenario:
```bash
python experiments/run_scenario.py --ulog /path/to/log.ulg
python scripts/compare_against_px4.py /path/to/log.ulg
```

## How the pieces fit together

```
synthetic scenario  ──┐
                       ├──> src/runner.py ──> src/ekf.py ──> src/integrity_monitor.py ──> src/benchmark.py / metrics.py
real PX4 .ulg log   ──┘         │                                                              │
   (src/px4_adapter.py          │                                                       reports/*.csv, *.png
    + px4_conversion.py)   src/data_io.py (shared schema)
```

- **`src/simulator.py`** — synthetic IMU/GNSS trajectory generator with injectable faults (`src/runner.py`'s `AVAILABLE_SCENARIOS`).
- **`src/px4_adapter.py` + `src/px4_conversion.py`** — real PX4 ULog ingestion, two stages (raw ULog → source-facing samples → pipeline-facing measurements). See `src/interfaces.py`'s module docstring for the full architecture rationale.
- **`src/ekf.py`** — the estimator. 2D linear Kalman filter (position, velocity, accel bias). Owned by Person N; nobody else touches its math.
- **`src/integrity_monitor.py`** — rule-based (not ML) trust-state classifier. See `docs/fault_detection_rules.md` and `docs/week3_report_A.md` for why rules were judged sufficient over an ML approach.
- **`src/benchmark.py` / `src/metrics.py`** — cross-scenario comparison table and error/plotting.
- **`scripts/generate_report.py`** — what `make demo`/`make report` actually run; assembles the customer-facing technical report.

## Current status (Week 4 decision gate)

See `ROADMAP.md`'s "Week 4 decision gate" section for the full checklist
answers. Headline items:

- **Synthetic fault detection**: rule-based detector catches
  dropout/jump/stale-fix/bias-drift reliably; delay/jitter faults
  still marginal (`reports/week4_technical_report.md`, regenerate for
  current numbers).
- **Real-log validation**: EKF tracks ground truth to ~1-2cm RMSE on
  a healthy real SITL log. Against PX4's own onboard estimate on a
  flight with genuine rotation, disagreement dropped from 866.84cm to
  627.27cm RMSE after fixing a body→NED accel rotation bug
  (`docs/px4_comparison.md` — worth reading in full, it's a good
  example of a multi-stage real investigation with two dead ends
  ruled out by data, not guessing). **The remaining gap was traced to
  one ~30-second violent maneuver** that a 2D linear filter isn't
  built to track as well as PX4's full 3D EKF2 — outside that window,
  accuracy matches PX4's own error floor almost exactly.
- **Open, not-yet-answered questions** (team scope calls, not
  engineering tasks): is that kind of maneuver representative of real
  customer flights (→ worth building a 3D estimator)? Does any
  customer actually care about this signal? Continue/narrow/pivot/stop
  decision for the whole project.

## Known limitations worth knowing about before extending this

- `src/ekf.py` is 2D-only (no altitude, no full 3D attitude state) —
  a deliberate Week 1 simplification, documented in its own docstring
  and `docs/estimator_design.md`'s "3D and orientation upgrade path".
- GNSS updates in `src/ekf.py` match to IMU rows by rounded-timestamp
  lookup; ~2.3% of real GNSS samples don't land on an exact match and
  silently produce no correction (`src/px4_conversion.py`'s module
  docstring has the measured details). Not yet resolved.
- `vehicle_attitude`'s ULog data has duplicate publication timestamps
  on at least one real log (`docs/px4_topic_mapping.md` §5) — caused a
  misleadingly large angular-rate outlier during the investigation
  above; worth knowing if you build more attitude-based diagnostics.
- No gravity compensation anywhere in the pipeline — deliberately: for
  the current 2D-horizontal-only output, it's mathematically proven to
  be a no-op (`docs/px4_comparison.md`'s "gravity compensation ruled
  out by construction" section has the derivation). Revisit only if
  the estimator becomes genuinely 3D.

## Who owned what

`ROADMAP.md` has full per-person, per-week deliverables. Short version:
Person H (hardware/sensor contract), Person N (estimator math), Person
D (data/integration/reproducibility — PX4 ingestion, benchmarking,
this doc), Person A (fault detection, rule-vs-ML evaluation). Git
history (`git log ROADMAP.md`) is a dated record of what shipped when,
since checkbox commits were kept alongside the related code all sprint.
