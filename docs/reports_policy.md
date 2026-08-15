# Reports Policy

## What stays local (gitignored)

Every `experiments/<id>/` directory — raw data, per-run plots, per-run
metrics. These are cheap to regenerate from a saved `config.json` and a
fixed seed, so there's no reason to commit them. Anyone can reproduce any
teammate's run with:

```bash
python experiments/run_scenario.py --scenario <name>
```

## What gets committed, under `reports/`

Only aggregated, reviewed outputs that the team actually wants to reference
later or show a customer:

- `reports/benchmark_latest.csv` — output of `make benchmark` /
  `python -m src.benchmark`. One row per scenario, most recent run of each.
  Regenerate and commit this whenever you want the team (or a customer
  conversation) to see current state — don't commit it on every local run.
- `reports/week4_technical_report.md` (or similar, once it exists) — the
  actual customer-facing benchmark writeup from the Week 4 gate.
- Anything explicitly called out as a milestone deliverable in `ROADMAP.md`.

## Rule of thumb

If it's reproducible from `config.json` + code, it stays local. If it's a
synthesis/decision artifact someone would otherwise have to re-derive or
ask you for, it goes in `reports/` and gets committed.

Don't commit raw experiment dirs even "just this once" — the whole point of
`data_io.py`'s save/load contract is that nobody needs to.
