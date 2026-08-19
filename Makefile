.PHONY: install test lint benchmark simulate simulate-all plot demo clean sitl-batch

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

demo:
	python experiments/run_scenario.py --scenario $(SCENARIO) && python -m src.metrics --latest

sitl-batch:
	python scripts/run_sitl_batch.py --runs $(RUNS) --duration $(DURATION) --run-pipeline

clean:
	rm -rf experiments/*/  __pycache__ .pytest_cache
