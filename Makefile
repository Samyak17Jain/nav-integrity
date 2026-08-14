.PHONY: install test lint benchmark simulate plot demo clean

SCENARIO ?= healthy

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

plot:
	python -m src.metrics --latest

demo:
	python experiments/run_scenario.py --scenario $(SCENARIO) && python -m src.metrics --latest

clean:
	rm -rf experiments/*/  __pycache__ .pytest_cache
