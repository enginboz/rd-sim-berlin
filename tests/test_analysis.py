"""Checks on the real processed data; skipped when the data have not been built."""

from datetime import timedelta

import polars as pl
import pytest

from rdsim.paths import BF_PARQUET_DIR

pytestmark = pytest.mark.skipif(
    not (BF_PARQUET_DIR / "missions.parquet").exists(), reason="processed data not built"
)


def test_critical_definition_break():
    from rdsim import analysis as a

    c = a.critical_definition_check().to_dicts()
    before, after = c
    assert before["critical_per_ems"] > 0.9
    assert after["critical_per_ems"] < 0.7
    assert abs(before["critical_per_rd1_rd4"] - 1) < 0.05
    assert abs(after["critical_per_rd1_rd2"] - 1) < 0.05


def test_break_is_on_the_documented_day():
    from rdsim import analysis as a

    d = a.critical_share_daily().with_columns(ratio=pl.col("critical") / pl.col("ems"))
    day = a.CRITICAL_DEFINITION_BREAK
    prev = d.filter(pl.col("date") == day - timedelta(days=1))["ratio"].item()
    on = d.filter(pl.col("date") == day)["ratio"].item()
    assert prev > 0.9 and on < 0.75


def test_planning_rooms_match_lor_2021():
    from rdsim.geo import GEO_RAW_DIR, load_lor
    from rdsim.io import load

    if not (GEO_RAW_DIR / "lor_2021_planning_room.geojson").exists():
        pytest.skip("LOR geometries not downloaded")
    geo_ids = set(load_lor("planning_room")["plr_id"])
    df = load("regional_planning_room")
    for year in df["year"].unique():
        assert set(df.filter(pl.col("year") == year)["planning_room_id"]) == geo_ids


def test_kv_handover_equals_rd5():
    from rdsim import analysis as a
    from rdsim.io import load

    k = load("kv_daily").join(
        load("mission_daily").select(
            pl.col("mission_created_date").alias("datum"), "mission_count_rd5"
        ),
        on="datum",
    )
    share_equal = (k[a.KV_HANDED] == k["mission_count_rd5"]).mean()
    assert share_equal > 0.95
