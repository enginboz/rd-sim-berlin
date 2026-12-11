"""Build the processed geodata in data/processed/geo/:

- stations.parquet       stations with type flags, coordinates and RTW/NEF turnout data
- demand_points.parquet  populated 100 m census cells in Berlin, by LOR planning room

    uv run scripts/build_geo.py
"""

import sys

import polars as pl

from rdsim.analysis import turnout_station_year
from rdsim.geo import GEO_PROCESSED_DIR, build_demand_points, build_stations
from rdsim.io import write_parquet

TURNOUT_YEARS = (2024, 2025)


def turnout_columns() -> pl.DataFrame:
    """Per station: alerts and mean turnout time for RTW and NEF, per year, wide."""
    out = None
    for vehicle in ("RTW", "NEF"):
        t = turnout_station_year(vehicle).filter(pl.col("year").is_in(TURNOUT_YEARS))
        for year in TURNOUT_YEARS:
            v = vehicle.lower()
            part = t.filter(pl.col("year") == year).select(
                pl.col("wache_nummer").alias("station_id"),
                pl.col("alerts").alias(f"{v}_alerts_{year}"),
                pl.col("turnout_s").round(1).alias(f"{v}_turnout_s_{year}"),
            )
            out = (
                part if out is None else out.join(part, on="station_id", how="full", coalesce=True)
            )
    return out


def main() -> int:
    stations = build_stations(turnout_columns())
    write_parquet(stations, GEO_PROCESSED_DIR / "stations.parquet")
    with_rtw = stations.filter(pl.col("rtw_alerts_2024").is_not_null())
    print(
        f"stations: {stations.height} ({stations['career'].sum()} career, "
        f"{with_rtw.height} with RTW alerts in 2024)"
    )

    # turnout stations that have no location → would be invisible to the model
    t_ids = set(turnout_columns()["station_id"])
    unmatched = sorted(t_ids - set(stations["station_id"]))
    if unmatched:
        print(f"WARNING: turnout stations without location: {', '.join(unmatched)}")

    points = build_demand_points()
    write_parquet(points, GEO_PROCESSED_DIR / "demand_points.parquet")
    print(
        f"demand points: {points.height:,} cells, population {points['population'].sum():,}, "
        f"{points['planning_room_id'].n_unique()} planning rooms, "
        f"{points['fallback'].sum()} fallback points"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
