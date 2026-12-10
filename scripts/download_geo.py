"""Download geodata into data/raw/geo/.

Currently: LOR 2021 geometries (planning rooms, district areas, prediction areas) from
the Geoportal Berlin WFS. Stations, population and the road network follow in phase 2.

    uv run scripts/download_geo.py
"""

from rdsim.geo import download_lor

if __name__ == "__main__":
    download_lor()
