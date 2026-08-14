.PHONY: install test simulate plot demo clean

SCENARIO ?= healthy

install:
	pip install -e . --break-system-packages

test:
	pytest -v

simulate:
	python experiments/run_scenario.py --scenario $(SCENARIO)

plot:
	python -m src.metrics --latest

demo:
	python experiments/run_scenario.py --scenario $(SCENARIO) && python -m src.metrics --latest

clean:
	rm -rf experiments/*/  __pycache__ .pytest_cache
