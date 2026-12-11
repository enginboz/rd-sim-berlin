"""Download geodata into data/raw/geo/: LOR 2021 geometries, fire/ambulance stations,
Census 2022 population (100 m grid) and the OpenStreetMap extract for Berlin.

    uv run scripts/download_geo.py            # skip files that are already present
    uv run scripts/download_geo.py --force    # download everything again
"""

import argparse

from rdsim.geo import download_geo

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--force", action="store_true", help="download again even if present")
    download_geo(skip_existing=not ap.parse_args().force)
