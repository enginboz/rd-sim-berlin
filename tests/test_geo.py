"""Checks on the processed geodata; skipped when it has not been built."""

import polars as pl
import pytest

from rdsim.geo import GEO_PROCESSED_DIR

pytestmark = pytest.mark.skipif(
    not (GEO_PROCESSED_DIR / "travel_times.parquet").exists(), reason="geodata not built"
)


@pytest.fixture(scope="module")
def geo():
    return {
        n: pl.read_parquet(GEO_PROCESSED_DIR / f"{n}.parquet")
        for n in ("stations", "demand_points", "travel_times")
    }


def test_demand_points_cover_all_planning_rooms(geo):
    pts = geo["demand_points"]
    assert pts["planning_room_id"].n_unique() == 542
    assert pts["point_id"].is_unique().all()
    # Census 2022: Berlin ≈ 3.6 million residents
    assert 3.5e6 < pts["population"].sum() < 3.7e6


def test_matrix_is_complete(geo):
    m = geo["travel_times"]
    assert m.height == geo["stations"].height * geo["demand_points"].height
    assert m["duration_s"].null_count() == 0
    assert (m["duration_s"] >= 0).all()


def test_stations_with_rtw_have_turnout(geo):
    s = geo["stations"].filter(pl.col("rtw_alerts_2024").is_not_null())
    assert s.height >= 65
    assert s["rtw_turnout_s_2024"].is_between(30, 300).all()
