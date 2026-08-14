# Contributing

## Adding An Experiment Scenario

Experiment scenarios live in `src/runner.py`.

1. Add a new entry to `AVAILABLE_SCENARIOS`.
2. Give it a stable lowercase name, a `SimConfig`, a short description, and any scenario metadata needed by the runner or later analysis.
3. Keep future fault details in `scenario_metadata` until the Week 2 fault injector defines its taxonomy.
4. Run it with:

```bash
make simulate SCENARIO=<name>
```

Every scenario must produce the standard experiment contract:

```text
config.json
raw_data.csv
estimate.csv
metrics.json
```

Additional local artifacts, such as `gnss_data.csv` and trajectory plots, are allowed.

Do not add battery/link health, RTL/auto-landing, VIO, RF/anti-jam, custom hardware, chip/FPGA, cloud dashboard, fleet management, or ML beyond a justified baseline before the Week 4 decision gate. Put out-of-scope ideas in `later-ideas.md` and move on.
