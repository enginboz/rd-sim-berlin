"""Build the station × demand-point travel-time matrix with OSRM (Docker).

    uv run scripts/build_travel_matrix.py

Needs data/raw/geo/berlin.osm.pbf (scripts/download_geo.py) and the processed stations and
demand points (scripts/build_geo.py). Writes data/processed/geo/travel_times.parquet
(car travel time in seconds and distance in metres, long format) and snapping.parquet
(distance from each coordinate to the nearest road).
"""

import sys
import time

import polars as pl

from rdsim.geo import GEO_PROCESSED_DIR, GEO_RAW_DIR, OSM_RAW
from rdsim.io import write_parquet
from rdsim.paths import PROCESSED_DIR
from rdsim.routing import prepare, server, travel_matrix


def main() -> int:
    stations = pl.read_parquet(GEO_PROCESSED_DIR / "stations.parquet")
    points = pl.read_parquet(GEO_PROCESSED_DIR / "demand_points.parquet")
    osrm_file = prepare(GEO_RAW_DIR / OSM_RAW, PROCESSED_DIR / "osrm")

    t0 = time.time()
    with server(osrm_file) as url:
        print(f"OSRM running; {stations.height} stations × {points.height:,} points")
        matrix, snaps = travel_matrix(url, stations, points)
    print(f"matrix built in {time.time() - t0:.0f} s")

    write_parquet(matrix, GEO_PROCESSED_DIR / "travel_times.parquet")
    write_parquet(snaps, GEO_PROCESSED_DIR / "snapping.parquet")

    nulls = matrix["duration_s"].null_count()
    nearest = (
        matrix.join(
            stations.filter(pl.col("rtw_alerts_2024").is_not_null()).select("station_id"),
            on="station_id",
        )
        .group_by("point_id")
        .agg(pl.col("duration_s").min())
    )
    print(f"rows: {matrix.height:,}, unreachable pairs: {nulls:,}")
    print(
        "car time to nearest station with RTW (s): "
        + ", ".join(f"{q}: {nearest['duration_s'].quantile(q / 100):.0f}" for q in (10, 50, 90, 99))
    )
    print(
        "snapping distance points (m): "
        + ", ".join(
            f"{q}: {snaps.filter(pl.col('kind') == 'point')['snap_m'].quantile(q / 100):.0f}"
            for q in (50, 90, 99)
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
