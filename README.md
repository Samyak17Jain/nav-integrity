# nav-integrity

Software-only navigation-integrity observer for PX4/ArduPilot.

## Scope Freeze (do not violate before Week 4 decision gate)

Building: synthetic IMU/GNSS sim, EKF, fault injection, integrity monitor
(TRUSTED/DEGRADED/UNTRUSTED/LOST), PX4 SITL integration, ULog replay,
benchmark report.

NOT building yet: battery/link health, RTL/auto-landing, VIO, RF/anti-jam,
custom hardware, chip/FPGA, cloud dashboard, fleet management, ML beyond a
justified baseline.

New ideas go in `later-ideas.md`. Do not touch that file until Week 4.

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
└── report.html
```
