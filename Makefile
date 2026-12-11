.PHONY: setup data geo parquet dictionary report geodata matrix test lint all clean-processed

setup:          ## create the environment
	uv sync

data:           ## download raw data (pinned commit, hash-checked)
	uv run scripts/download_bf_data.py

geo:            ## download geodata (LOR, stations, census, OSM)
	uv run scripts/download_geo.py

parquet:        ## CSV/XLSX → Parquet
	uv run scripts/build_parquet.py

dictionary:     ## regenerate docs/data_dictionary.md
	uv run scripts/build_data_dictionary.py

report:         ## figures and tables of the exploratory report
	uv run scripts/build_eda_report.py

geodata:        ## stations and demand points
	uv run scripts/build_geo.py

matrix:         ## travel-time matrix with OSRM (needs Docker)
	uv run scripts/build_travel_matrix.py

test:
	uv run pytest -q

lint:
	uv run ruff check src scripts tests
	uv run ruff format --check src scripts tests

all: setup data geo parquet dictionary report geodata matrix test

clean-processed:
	rm -rf data/processed/bf
