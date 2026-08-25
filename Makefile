.PHONY: install test lint benchmark simulate simulate-all plot report demo clean sitl-batch

SCENARIO ?= healthy
RUNS ?= 5
DURATION ?= 30

install:
	pip install -e ".[dev]" --break-system-packages

test:
	pytest -v

lint:
	ruff check .

benchmark:
	python -m src.benchmark

simulate:
	python experiments/run_scenario.py --scenario $(SCENARIO)

simulate-all:
	python experiments/run_scenario.py --all

plot:
	python -m src.metrics --latest

report:
	python scripts/generate_report.py

# One-command customer demo: run every registered scenario, rebuild the
# benchmark table, and generate reports/week4_technical_report.md +
# reports/scenario_comparison.png.
demo:
	python scripts/generate_report.py --run-all

sitl-batch:
	python scripts/run_sitl_batch.py --runs $(RUNS) --duration $(DURATION) --run-pipeline

clean:
	rm -rf experiments/*/  __pycache__ .pytest_cache
