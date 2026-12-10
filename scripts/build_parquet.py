"""Convert raw data in data/raw/bf_open_data/ into typed Parquet files in data/processed/bf/.

uv run scripts/build_parquet.py               # all datasets
uv run scripts/build_parquet.py kv_daily      # selected ones only
"""

import argparse
import json
import shutil
import sys

from rdsim.io import DATASETS, DATASETS_BY_NAME, build_dataset, parquet_path, write_parquet
from rdsim.paths import BF_MANIFEST, BF_PARQUET_DIR


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("names", nargs="*", help=f"choose from: {', '.join(DATASETS_BY_NAME)}")
    args = ap.parse_args()

    unknown = set(args.names) - set(DATASETS_BY_NAME)
    if unknown:
        ap.error(f"unknown: {', '.join(sorted(unknown))}")
    selected = [DATASETS_BY_NAME[n] for n in args.names] if args.names else DATASETS

    for ds in selected:
        df = build_dataset(ds)
        out = parquet_path(ds.name)
        write_parquet(df, out)
        print(
            f"{ds.name:<38} {df.height:>10,} rows  {df.width:>3} cols  "
            f"{out.stat().st_size / 1e6:6.1f} MB"
        )

    # keep the data state next to the Parquet files
    if BF_MANIFEST.exists():
        shutil.copy(BF_MANIFEST, BF_PARQUET_DIR / "SOURCE_MANIFEST.json")
        commit = json.loads(BF_MANIFEST.read_text())["commit"]
        print(f"Source: BF-Open-Data @ {commit[:12]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
