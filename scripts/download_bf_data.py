"""Download the Berlin Fire Brigade open data into data/raw/bf_open_data/.

Examples:
    uv run scripts/download_bf_data.py                 # pinned commit (reproducible)
    uv run scripts/download_bf_data.py --ref main      # latest upstream state
    uv run scripts/download_bf_data.py --only KV_Data Daily_Data
    uv run scripts/download_bf_data.py --verify        # only check local files
"""

import argparse
import sys

from rdsim.download import DEFAULT_REF, download, verify
from rdsim.paths import BF_RAW_DIR


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--ref", default=DEFAULT_REF, help="commit, branch or tag (default: pinned)")
    ap.add_argument("--only", nargs="*", help="only these subfolders of Datasets/")
    ap.add_argument("--verify", action="store_true", help="only check against MANIFEST.json")
    args = ap.parse_args()

    if args.verify:
        problems = verify(BF_RAW_DIR)
        for p in problems:
            print(p)
        print("OK" if not problems else f"{len(problems)} problems")
        return 1 if problems else 0

    download(BF_RAW_DIR, ref=args.ref, only=args.only)
    return 0


if __name__ == "__main__":
    sys.exit(main())
