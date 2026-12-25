.PHONY: install test run-offline run validate

install:
	python3 -m venv .venv
	.venv/bin/pip install -e '.[dev]'

test:
	.venv/bin/pytest

run-offline:
	.venv/bin/python -m pharma_daily run --offline --fixture tests/fixtures/documents.json --skip-notify

run:
	.venv/bin/python -m pharma_daily run

validate:
	.venv/bin/python -m pharma_daily validate-config
