"""Generate docs/data_dictionary.md from the Parquet files in data/processed/bf/.

uv run scripts/build_data_dictionary.py
"""

from rdsim.dictionary import write

if __name__ == "__main__":
    print(f"written: {write()}")
