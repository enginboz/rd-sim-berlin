.PHONY: setup data parquet dictionary test lint all clean-processed

setup:          ## create the environment
	uv sync

data:           ## download raw data (pinned commit, hash-checked)
	uv run scripts/download_bf_data.py

parquet:        ## CSV/XLSX → Parquet
	uv run scripts/build_parquet.py

dictionary:     ## regenerate docs/data_dictionary.md
	uv run scripts/build_data_dictionary.py

test:
	uv run pytest -q

lint:
	uv run ruff check src scripts tests
	uv run ruff format --check src scripts tests

all: setup data parquet dictionary test

clean-processed:
	rm -rf data/processed/bf
