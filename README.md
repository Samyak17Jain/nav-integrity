# nav-integrity

Software-only navigation-integrity observer for PX4/ArduPilot.

## Scope Freeze — Month 1 (complete)

Month 1's one-month sprint scope, held through its Week 4 decision
gate: synthetic IMU/GNSS sim, EKF, fault injection, integrity monitor
(TRUSTED/DEGRADED/UNTRUSTED/LOST), PX4 SITL integration, ULog replay,
benchmark report. Explicitly not built: battery/link health,
RTL/auto-landing, VIO, RF/anti-jam, custom hardware, chip/FPGA, cloud
dashboard, fleet management, ML beyond a justified baseline. See
`ROADMAP.md` for the full record of what shipped.

## Month 2 scope

See `ROADMAP_MONTH2.md` for the current phase: three parallel tracks
(product hardening, navigation/scientific validation, customer
discovery). Month 1's freeze is relaxed in one specific way — H may now
build a small, verifiable RTL timestamp/stream-health block — but the
rest of Month 1's boundary still holds: no full EKF in RTL, no FPGA
board integration yet, no custom chip, no ML beyond a justified
baseline, nothing built against an unproven customer requirement.

New ideas go in `later-ideas.md`.

## Quickstart

`make` is not required. The team runs commands directly via `pytest`/`python`;
the Makefile targets below are just thin wrappers around the same commands
and can be used interchangeably if you have `make` installed.

```bash
pip install -e . --break-system-packages   # or: make install
pytest -v                                   # or: make test
python experiments/run_scenario.py --scenario healthy   # or: make simulate
python -m src.metrics --latest              # or: make plot
```

## Repo layout

```
src/            estimator, simulator, integrity monitor, data I/O, metrics
tests/          unit tests
datasets/       synthetic/ sitl/ real/
experiments/    one folder per experiment run (config, data, metrics, plots)
reports/        generated benchmark reports
docs/           sensor contract, coordinate frames, timestamp contract
```

## Adding scenarios

See `CONTRIBUTING.md` for the scenario registry workflow. Week 1 supports
`healthy`; future fault scenarios should extend the registry while preserving
the experiment output contract below.

## Experiment output contract

Every experiment run produces:

```
experiments/<experiment_id>/
├── config.json
├── raw_data.csv
├── estimate.csv
├── metrics.json
├── gnss_data.csv
└── trajectory_plot.png
```

## Handoff

New to this repo? See `docs/handoff.md` for a start-here map: how the
pieces fit together, current status, and known limitations, without
having to re-derive it from the full `ROADMAP.md`/`docs/` history.

## Roadmap

`ROADMAP.md` is Month 1's completed 4-week, 4-person sprint plan and
record of what shipped. `ROADMAP_MONTH2.md` is the current phase: three
parallel tracks (product hardening, navigation/scientific validation,
customer discovery), same per-person weekly structure.

As you complete a task, check it off directly in the current roadmap
file (`- [ ]` → `- [x]`) and commit that change along with the related
code, e.g.:

```bash
git add ROADMAP_MONTH2.md src/whatever_you_built.py
git commit -m "month2-week1(N): freeze estimator outputs, prep demo"
git push
```

Keep the checkbox commit in the same commit as the work when possible —
that way `git log ROADMAP_MONTH2.md` doubles as a dated record of what
actually shipped and when, without a separate status meeting.

