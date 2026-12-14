.PHONY: check lint typecheck test format territory-base regime-data mysociety-ep mysociety-ep-qids

check: lint typecheck test

lint:
	ruff check .
	ruff format --check .

typecheck:
	mypy

test:
	pytest -q

format:
	ruff check --fix .
	ruff format .

territory-base:
	python -m jobs.territory_base

regime-data:
	python -m jobs.regime_data

mysociety-ep:
	python -m jobs.mysociety_ep

mysociety-ep-qids:
	python -m jobs.mysociety_ep_qids
